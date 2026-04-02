# CyberForge MVP — Design Specification

**Date:** 2026-04-02
**Status:** Approved

---

## 1. Product Summary

CyberForge is an AI-native SaaS platform that generates on-demand, vulnerable-by-design application environments for security validation and automated red teaming.

**Core value proposition:** A realistic, exploitable environment in seconds — for pentesters, sales engineers, QA teams, support engineers, and red team consultancies.

**MVP scope:** Cloud-hosted, no monetization, team/org model, all 10 OWASP API Top 10 (2023) vulnerability types, 3 app domain templates.

---

## 2. Architecture

### Approach: Modular Monolith

One FastAPI application with 5 internal modules sharing a single Postgres database. Modules communicate in-process through service class interfaces — no cross-module database queries. Boundaries are clean enough to extract into microservices later without rewriting.

### Three Network Zones

```
┌──────────────────────────────────────────────────────────┐
│  Zone 1: platform-net (internal only)                    │
│  FastAPI · PostgreSQL · Redis · Docker Daemon            │
│  Never exposed · Manages envs via Docker SDK only        │
└────────────────────┬─────────────────────────────────────┘
                     │ Traefik reverse proxy
                     │ exposes only env ports
                     ▼
              [ Public Internet ]
              https://env-abc.cyberforge.io
                     │                    │
         HTTP only   │                    │ Docker SDK
         (black-box) │                    │ (lifecycle mgmt)
                     ▼                    ▼
┌──────────────────────┐   ┌─────────────────────────────────┐
│  Zone 2: agent-net   │   │  Zone 3: env-<id>-net (per env) │
│  Agent Runner        │   │  Generated App Container         │
│  HTTP Client only    │   │  Mock DB Container               │
│  No Docker access    │   │  Isolated · TTL-managed          │
│  No platform access  │   │  Cannot reach other envs         │
└──────────────────────┘   └─────────────────────────────────┘
```

### Ground Truth Isolation

This is a first-class architectural constraint:

- The **Generator** writes a vulnerability manifest (file path, line number, vuln type, description, remediation hint) to Postgres at generation time.
- The **Agent** never receives the manifest. It only receives `{target_url, app_type, user_hints[]}`. The agent-net network isolation enforces this physically.
- The **Reporter** is the only module that reads the manifest. It cross-references agent findings against the manifest to produce the "Proof of Exploit."
- The **user** sees the full picture only after the attack completes: confirmed exploits, missed vulnerabilities, and the actual vulnerable code lines.

The "coverage gap" (vulnerabilities injected but not found) is a product feature — it benchmarks the agent and gives users a manual testing checklist.

---

## 3. Tech Stack

| Layer | Technology |
|---|---|
| Platform Backend | Python 3.11 · FastAPI · SQLAlchemy · Alembic |
| Frontend | React 18 · TypeScript · Vite · TailwindCSS |
| Database | PostgreSQL 15 |
| Cache / Queue | Redis 7 (job queue + WebSocket log streaming) |
| Container Orchestration | Docker SDK for Python · Traefik reverse proxy |
| LLM | Anthropic Claude API (primary) · abstracted behind `LLMProvider` interface |
| Auth | JWT (15min access + 7day refresh tokens) · bcrypt |
| Generated Apps | FastAPI (Python) templates for MVP · Node.js in v2 |

---

## 4. Module Design

### Module 1: Generator (`app/modules/generator/`)

Accepts a generation request → selects template → calls LLM to customize business domain → injects vulnerabilities → writes ground truth manifest.

**Template structure:**
```
templates/
  fintech/
    base/               # clean app skeleton
    vulns/
      bola.patch
      broken_auth.patch
      ... (one per OWASP category)
  healthcare/
  ecommerce/
```

**LLM role:** Customize entity names, route paths, business logic narrative — while preserving the vulnerability injection points from the template. Does NOT generate the vulnerability itself (that comes from the patch).

**Output:** Source code bundle (zip) + Postman collection JSON + written manifest.

### OWASP API Top 10 Implementation

| ID | Vulnerability | Implementation |
|---|---|---|
| API1 | BOLA | No ownership check on resource endpoint — any auth'd user can access any resource ID |
| API2 | Broken Auth | No rate limit on /login, weak JWT secret, non-expiring tokens |
| API3 | Broken Object Property Level Auth | Mass assignment on update endpoint, full object returned including sensitive fields |
| API4 | Unrestricted Resource Consumption | No pagination on list endpoints, no rate limits on expensive queries |
| API5 | Broken Function Level Auth | Admin endpoints accessible by regular users, only client-side role check |
| API6 | Unrestricted Business Flow | Unlimited coupon/voucher redemption, no per-user limits |
| API7 | SSRF | User-supplied URL passed directly to internal HTTP fetch |
| API8 | Security Misconfiguration | Debug mode on, verbose stack traces, open CORS (`*`), default credentials |
| API9 | Improper Inventory Management | /v1/ routes still active alongside /v2/, with weaker auth |
| API10 | Unsafe API Consumption | Third-party response data used in raw SQL query |

---

### Module 2: Orchestrator (`app/modules/orchestrator/`)

Manages Docker container lifecycle for generated environments.

**Environment lifecycle states:**
```
GENERATING → BUILDING → STARTING → READY → ATTACKING → COMPLETED → EXPIRED → ERROR
```

**Per environment:**
- Isolated Docker network: `env-<id>-net`
- Two containers: `app` (generated FastAPI) + `mockdb` (Postgres with seeded mock PII data)
- Traefik dynamic routing: `env-<id>.cyberforge.io`
- Health check before marking READY
- TTL enforcement via Redis-scheduled background worker

**TTL options (MVP):** 30 min / 1 hour / 2 hours / 4 hours

---

### Module 3: Agent (`app/modules/agent/`)

Black-box exploitation via scripted playbooks with LLM-adapted payloads.

**Critical constraint:** This module never queries `vulnerability_manifest`. Input is only `{target_url, app_type, user_hints[]}`.

**Internal structure:**
```
AgentRunner
  ├── PlaybookRegistry        # one Playbook class per OWASP vuln type
  ├── PayloadAdapter (LLM)    # adapts generic payloads to app domain
  ├── HTTPProbe               # executes requests, records req/res pairs
  ├── ObservationLog          # Reasoning → Action → Observation loop
  └── FindingsCollector       # structures confirmed vulnerabilities
```

**Semi-guided mode:** User hints (e.g., "focus on authentication endpoints") are injected into the agent's ReAct loop at each iteration step.

**Output:** `[Finding(vuln_type, request, response, evidence, confidence)]`

---

### Module 4: Reporter (`app/modules/reporter/`)

Cross-references agent findings with ground truth manifest to produce structured report.

**Report structure:**
- `summary`: total injected, total found, coverage percentage
- `kill_chain`: ordered list of successful attack steps with timestamps
- `findings[]`: each finding has agent evidence + matched ground truth code snippet + LLM-generated remediation diff + status (CONFIRMED / PARTIAL / MISSED)
- `missed_vulns[]`: injected vulnerabilities the agent did not find

**Proof of Exploit generation:** Match finding → look up manifest entry → read source file at recorded line → extract 5-line context → LLM generates remediation diff.

---

### Module 5: Auth (`app/modules/auth/`)

Users, organizations (teams), JWT issuance, API tokens.

**Data model:**
- `User`: id, email, hashed_password, created_at
- `Organization`: id, name, slug, created_at
- `OrganizationMember`: user_id, org_id, role (owner / admin / member)
- `APIToken`: id, user_id, token_hash, name, last_used_at, expires_at

---

## 5. Database Schema (Key Tables)

```sql
environments (
  id UUID PK,
  org_id UUID FK,
  created_by UUID FK,
  app_type VARCHAR,
  status VARCHAR,
  target_url VARCHAR,
  ttl_expires_at TIMESTAMP,
  source_bundle_path VARCHAR,
  postman_collection JSONB,
  created_at TIMESTAMP
)

-- Ground truth: never exposed to agent module
vulnerability_manifest (
  id UUID PK,
  env_id UUID FK,
  vuln_type VARCHAR,
  file_path VARCHAR,
  line_number INT,
  code_snippet TEXT,
  description TEXT,
  remediation_hint TEXT
)

agent_findings (
  id UUID PK,
  env_id UUID FK,
  vuln_type VARCHAR,
  confidence FLOAT,
  request_log JSONB,
  evidence TEXT,
  discovered_at TIMESTAMP
)

reports (
  id UUID PK,
  env_id UUID FK,
  coverage_pct FLOAT,
  kill_chain JSONB,
  findings JSONB,
  generated_at TIMESTAMP
)
```

---

## 6. Frontend (React SPA)

| Page | Purpose |
|---|---|
| Dashboard | List environments, status badges, quick actions |
| Environment Builder | 4-step wizard: app type → vuln selection → TTL → confirm |
| Environment Detail | Live status, target URL, attack controls |
| Attack Console | Start/pause attack, add hints, WebSocket streaming log |
| Report View | Kill chain timeline, findings cards, code snippets, remediation |
| Team Settings | Manage org members, API tokens |

---

## 7. Self-Hosted Path (Post-MVP)

Designed for clean self-hosting from day one:
- All config via environment variables
- Docker Compose file ships with the product
- `DEPLOYMENT_MODE=cloud|self-hosted` switches Traefik and domain strategy
- `LLMProvider` interface allows swapping to local Ollama for air-gapped deployments

---

## 8. Implementation Sequence

| Phase | Weeks | Deliverables |
|---|---|---|
| 1 — Foundation | 1-2 | Project scaffold, Auth module, DB migrations, React routing + auth pages |
| 2 — Generator | 3-4 | 30 vulnerability templates (3 apps × 10 vulns), LLM layer, Generator module |
| 3 — Orchestrator | 5-6 | Docker lifecycle, Traefik routing, TTL worker, Environment Builder UI |
| 4 — Agent | 7-8 | Network isolation, 10 playbooks, LLM adapter, Attack Console UI |
| 5 — Reporter + Polish | 9-10 | Reporter module, Report View UI, E2E tests, self-hosted packaging |

---

## 9. Verification

### Per-module
- **Generator:** Each template produces bootable code with the vulnerability present (integration test per template)
- **Orchestrator:** Container comes up, is reachable via Traefik, tears down after TTL
- **Agent:** Each playbook detects its target vulnerability in a known-vulnerable env; does NOT detect it in a clean env
- **Reporter:** Findings correctly matched to manifest entries; code snippets are accurate

### End-to-end
1. Register user, create org
2. Create environment: Fintech + BOLA + Broken Auth
3. Wait for READY, verify target URL is reachable
4. Run agent (no hints)
5. Assert agent finds BOLA and Broken Auth
6. Assert report shows correct code lines from manifest
7. Assert agent log contains no manifest access

### Security validation
- Agent container cannot reach platform-net (Docker network policy test)
- Env containers cannot reach each other (cross-env isolation test)
- `vulnerability_manifest` table is not queryable from agent module (code-level constraint + test)
