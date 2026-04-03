# CyberForge — Architecture Reference

## System Overview

CyberForge is a **Modular Monolith** — one FastAPI application with 5 internal modules, a React SPA frontend, and Docker-orchestrated ephemeral environments. Module boundaries are strict (service class interfaces, no cross-module DB queries) so individual modules can be extracted into microservices later without rewriting.

---

## Network Topology

Three isolated Docker networks. No container ever joins more than one zone.

```
┌──────────────────────────────────────────────────────────────┐
│  ZONE 1: platform-net                                        │
│                                                              │
│  ┌─────────────┐  ┌──────────────┐  ┌──────┐  ┌─────────┐  │
│  │  FastAPI    │  │  PostgreSQL  │  │Redis │  │ Docker  │  │
│  │  :8000      │  │  :5432       │  │:6379 │  │ Daemon  │  │
│  └─────────────┘  └──────────────┘  └──────┘  └─────────┘  │
│                                                              │
│  Never exposed to internet. Manages envs via Docker SDK.     │
└───────────────────────────┬──────────────────────────────────┘
                            │
                    ┌───────▼────────┐
                    │    Traefik     │  ← only bridge between zones
                    │  Reverse Proxy │    routes *.cyberforge.io
                    └───────┬────────┘    to correct env container
                            │
                    [ Public Internet ]
                    env-abc.cyberforge.io
                           / \
              HTTP only   /   \  Docker SDK (lifecycle only)
             (black-box) /     \
                        ▼       ▼
┌─────────────────────────┐  ┌──────────────────────────────────┐
│  ZONE 2: agent-net      │  │  ZONE 3: env-<id>-net            │
│                         │  │                                  │
│  ┌───────────────────┐  │  │  ┌──────────────┐  ┌─────────┐  │
│  │  AgentRunner      │  │  │  │  Generated   │  │ MockDB  │  │
│  │  HTTP client only │  │  │  │  App :8080   │  │ :5432   │  │
│  │  No Docker socket │  │  │  └──────────────┘  └─────────┘  │
│  │  No platform-net  │  │  │                                  │
│  └───────────────────┘  │  │  Isolated per environment.       │
│                         │  │  Cannot reach other env networks. │
└─────────────────────────┘  └──────────────────────────────────┘
```

### Why three zones?

| Zone | Purpose | Can reach |
|---|---|---|
| platform-net | Platform internals | Redis, Postgres, Docker daemon |
| agent-net | Black-box attacker simulation | Public env URLs only (HTTP) |
| env-\<id\>-net | Isolated target environment | Nothing outside its own network |

---

## Module Map

```
app/
├── main.py                  # FastAPI app, router registration, exception handlers
├── config.py                # All settings via pydantic-settings (env vars)
├── database.py              # Async SQLAlchemy engine + session factory
├── models/                  # SQLAlchemy ORM models (shared across modules)
│
├── modules/
│   ├── auth/
│   │   ├── service.py       # AuthService: register, login, token refresh, org mgmt
│   │   ├── router.py        # POST /auth/register, /auth/login, /auth/refresh
│   │   └── schemas.py       # Pydantic request/response models
│   │
│   ├── generator/
│   │   ├── service.py           # GeneratorService: orchestrates pipeline
│   │   ├── template_loader.py   # reads base skeleton + vuln snippets from templates/
│   │   ├── domain_customizer.py # LLM call — renames entities/fields/copy, returns JSON map
│   │   ├── vuln_injector.py     # finds # CF_INJECT: <vuln> markers, inserts snippets
│   │   ├── manifest_writer.py   # writes vulnerability_manifest rows after injection
│   │   ├── bundle_builder.py    # zips source + generates Postman collection
│   │   ├── router.py            # POST /environments, GET /environments, GET /environments/{id}
│   │   └── schemas.py
│   │
│   ├── orchestrator/
│   │   ├── service.py       # OrchestratorService: Docker lifecycle, TTL, Traefik
│   │   ├── router.py        # GET/DELETE /environments/{id}
│   │   ├── worker.py        # Background TTL enforcement worker (Redis queue)
│   │   └── schemas.py
│   │
│   ├── agent/
│   │   ├── service.py       # AgentService: run attack, stream logs, collect findings
│   │   ├── router.py        # POST /environments/{id}/attack, WebSocket /ws/attack/{id}
│   │   ├── runner.py        # AgentRunner: ReAct loop orchestration
│   │   ├── playbooks/       # One file per OWASP vuln type
│   │   │   ├── base.py      # BasePlaybook abstract class
│   │   │   ├── bola.py
│   │   │   ├── broken_auth.py
│   │   │   ├── mass_assignment.py
│   │   │   ├── resource_consumption.py
│   │   │   ├── broken_function_auth.py
│   │   │   ├── business_flow.py
│   │   │   ├── ssrf.py
│   │   │   ├── misconfiguration.py
│   │   │   ├── inventory.py
│   │   │   └── unsafe_api.py
│   │   ├── adapter.py       # PayloadAdapter: LLM-based payload customization
│   │   └── schemas.py
│   │
│   └── reporter/
│       ├── service.py       # ReporterService: manifest cross-ref, Proof of Exploit
│       ├── router.py        # GET /environments/{id}/report
│       └── schemas.py
│
└── shared/
    ├── llm.py               # LLMProvider interface + Claude implementation
    ├── exceptions.py        # Typed exceptions + global handler
    └── deps.py              # FastAPI dependency injection helpers
```

---

## Data Flow: Environment Lifecycle

```
User Request
    │
    ▼
POST /environments
    │
    ├─► GeneratorService.generate(app_type, vuln_types)
    │       │
    │       ├─► Load base template for app_type
    │       ├─► Apply vuln patches for each selected vuln_type
    │       ├─► LLM: customize business domain (entity names, routes, narrative)
    │       ├─► Write source bundle to disk
    │       ├─► Write vulnerability_manifest rows to DB  ← ground truth
    │       └─► Return: env_id, bundle_path, postman_collection
    │
    ├─► OrchestratorService.deploy(env_id, bundle_path)
    │       │
    │       ├─► Create Docker network: env-<id>-net
    │       ├─► Build image from bundle
    │       ├─► Start app + mockdb containers
    │       ├─► Register Traefik routing rule
    │       ├─► Health check loop → mark READY
    │       └─► Schedule TTL teardown in Redis queue
    │
    └─► Return: { env_id, status: READY, target_url, ttl_expires_at }
```

## Data Flow: Attack Run

```
POST /environments/{id}/attack
    │
    ├─► AgentService.run_attack(env_id, hints)
    │       │
    │       │   [agent-net: outbound HTTP only]
    │       │
    │       ├─► For each selected playbook:
    │       │       ├─► PayloadAdapter.adapt(playbook, app_type)  ← LLM call
    │       │       ├─► HTTPProbe.execute(target_url, adapted_payload)
    │       │       ├─► Observe response → Reasoning step
    │       │       ├─► Stream log entry via Redis pub/sub → WebSocket
    │       │       └─► On success: record Finding
    │       │
    │       └─► Return: [Finding(vuln_type, request, response, evidence, confidence)]
    │
    └─► ReporterService.generate_report(env_id, findings)
            │
            ├─► For each finding:
            │       ├─► Match to vulnerability_manifest by vuln_type  ← only place manifest is read
            │       ├─► Read source file at manifest.line_number
            │       ├─► Extract 5-line code context
            │       └─► LLM: generate remediation suggestion
            │
            ├─► Build kill_chain (ordered finding timeline)
            ├─► Identify missed_vulns (manifest entries with no matching finding)
            └─► Write report to DB
```

---

## Database Schema

```sql
-- Auth
users (id UUID PK, email, hashed_password, created_at)
organizations (id UUID PK, name, slug, created_at)
organization_members (user_id FK, org_id FK, role, joined_at)
api_tokens (id UUID PK, user_id FK, token_hash, name, last_used_at, expires_at)

-- Environments
environments (
  id UUID PK, org_id FK, created_by FK,
  app_type VARCHAR,    -- fintech | healthcare | ecommerce
  status VARCHAR,      -- GENERATING | BUILDING | STARTING | READY | ATTACKING | COMPLETED | EXPIRED | ERROR
  target_url VARCHAR,
  ttl_expires_at TIMESTAMP,
  source_bundle_path VARCHAR,
  postman_collection JSONB,
  created_at TIMESTAMP
)

-- Ground truth — ONLY reporter module reads this
vulnerability_manifest (
  id UUID PK, env_id FK,
  vuln_type VARCHAR,   -- BOLA | BROKEN_AUTH | MASS_ASSIGNMENT | ...
  file_path VARCHAR,
  line_number INT,
  code_snippet TEXT,
  description TEXT,
  remediation_hint TEXT
)

-- Agent output — NEVER contains manifest data
agent_findings (
  id UUID PK, env_id FK,
  vuln_type VARCHAR,
  confidence FLOAT,
  request_log JSONB,   -- { method, url, headers, body, response_status, response_body }
  evidence TEXT,
  discovered_at TIMESTAMP
)

-- Final report
reports (
  id UUID PK, env_id FK,
  coverage_pct FLOAT,
  kill_chain JSONB,
  findings JSONB,      -- merged: agent_finding + ground_truth + remediation + status
  missed_vulns JSONB,
  generated_at TIMESTAMP
)
```

---

## LLM Usage Points

| Location | Purpose | Model |
|---|---|---|
| `generator/service.py` | Customize template business domain | Claude (high quality) |
| `agent/adapter.py` | Adapt generic payloads to app-specific routes/fields | Claude (fast) |
| `reporter/service.py` | Generate remediation diff suggestions | Claude (high quality) |

All calls go through `app/shared/llm.py` `LLMProvider` — never direct SDK calls in module code.

---

## Key Invariants

These must never be violated:

1. **`agent` module never imports from `reporter` module and never queries `vulnerability_manifest`**
2. **Agent container runs in `agent-net` with no access to `platform-net` or any `env-<id>-net`**
3. **Platform services never join `env-<id>-net` or `agent-net`**
4. **Each environment runs in its own `env-<id>-net` — no shared networks between environments**
5. **All config via environment variables — no hardcoded secrets, URLs, or credentials**
6. **All LLM calls via `LLMProvider` — no direct Anthropic SDK calls in module code**
