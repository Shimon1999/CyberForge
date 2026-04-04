# CyberForge — Claude Code Context

## What This Project Is

CyberForge is an AI-native SaaS platform that generates on-demand, vulnerable-by-design application environments for security validation and automated red teaming. Users select an app type and OWASP API Top 10 vulnerabilities, get a live exploitable environment in seconds, then run an AI red team agent against it and receive a detailed exploit report.

## Architecture

**Modular Monolith** — FastAPI backend with 5 internal modules, React SPA frontend, PostgreSQL, Redis, Docker-based ephemeral environments, Traefik reverse proxy.

See [docs/architecture.md](docs/architecture.md) for the full architecture reference.
See [docs/superpowers/specs/2026-04-02-cyberforge-mvp-design.md](docs/superpowers/specs/2026-04-02-cyberforge-mvp-design.md) for the full design spec.

## Project Structure

```
cyberforge/
├── app/                        # FastAPI backend
│   ├── main.py                 # App entrypoint, router registration
│   ├── config.py               # Settings via pydantic-settings
│   ├── database.py             # SQLAlchemy engine + session
│   ├── models/                 # SQLAlchemy ORM models
│   ├── modules/
│   │   ├── auth/               # Users, orgs, JWT, API tokens
│   │   ├── generator/          # Template selection, LLM customization, manifest
│   │   ├── orchestrator/       # Docker lifecycle, TTL, Traefik
│   │   ├── agent/              # Exploit playbooks, ReAct loop, findings
│   │   └── reporter/           # Manifest cross-reference, Proof of Exploit
│   └── shared/                 # Shared utilities (LLMProvider, exceptions, schemas)
├── frontend/                   # React 18 + TypeScript + Vite + TailwindCSS
├── templates/                  # Vulnerable app templates
│   ├── fintech/
│   ├── healthcare/
│   ├── ecommerce/
│   └── saas/                   # Planned — see template registry below
├── migrations/                 # Alembic migrations
├── tests/                      # Pytest test suite
├── docker/                     # Dockerfiles for platform services
├── docker-compose.yml          # Local dev: Postgres, Redis, Traefik
├── docs/
│   ├── architecture.md
│   └── superpowers/specs/
└── CLAUDE.md
```

## Critical Rules

### Ground Truth Isolation — NEVER BREAK THIS
The `vulnerability_manifest` table contains the ground truth of what vulnerabilities were injected and where. **The agent module must never query this table.** This is what makes the red team simulation credible.
- `app/modules/agent/` — no imports from `reporter`, no queries to `vulnerability_manifest`
- `app/modules/reporter/` — the only module allowed to read `vulnerability_manifest`

### Module Boundaries
Modules communicate through their public service class interface only. No cross-module direct database queries. Example: `orchestrator` calls `generator.GeneratorService.get_bundle(env_id)`, it does not query the `environments` table directly.

### Network Isolation
- `platform-net` — platform services only, never joined by env or agent containers
- `agent-net` — agent runner only, outbound HTTP to public URLs only, no Docker socket access
- `env-<id>-net` — one per environment, app + mockdb containers only

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11 · FastAPI · SQLAlchemy 2.x · Alembic · Pydantic v2 |
| Frontend | React 18 · TypeScript · Vite · TailwindCSS |
| Database | PostgreSQL 15 |
| Queue / Cache | Redis 7 |
| Container Orchestration | Docker SDK for Python · Traefik v3 |
| LLM | Anthropic Claude API — abstracted via `app/shared/llm.py` `LLMProvider` |
| Auth | JWT (PyJWT 2.8.0) · bcrypt (passlib, bcrypt==4.3.0) |
| Testing | Pytest · pytest-asyncio · httpx (async test client) |

## Coding Conventions

- **Python:** type hints everywhere, Pydantic v2 models for all request/response schemas, async/await throughout
- **Module service pattern:** each module exposes a `*Service` class (e.g., `GeneratorService`) injected via FastAPI `Depends()`
- **Config:** all secrets and env-specific values via `app/config.py` (pydantic-settings), never hardcoded
- **Errors:** raise typed exceptions from `app/shared/exceptions.py`, handled by global exception handler in `main.py`
- **Migrations:** always use Alembic — never modify tables manually or use `create_all()`
- **Frontend:** functional components only, no class components; custom hooks in `frontend/src/hooks/`; API calls via `frontend/src/api/` client layer

## LLM Usage

The `LLMProvider` interface in `app/shared/llm.py` abstracts all LLM calls. Use it everywhere — never call the Anthropic SDK directly from module code. This keeps the LLM swappable (Claude → Gemini → Ollama for self-hosted).

```python
from app.shared.llm import get_llm_provider

async def customize_template(prompt: str) -> str:
    llm = get_llm_provider()
    return await llm.complete(prompt)
```

## Environment Variables

```
# Required
DATABASE_URL=postgresql+asyncpg://user:pass@localhost/cyberforge
REDIS_URL=redis://localhost:6379
ANTHROPIC_API_KEY=sk-ant-...
JWT_SECRET_KEY=...
JWT_REFRESH_SECRET_KEY=...

# Docker / Traefik
DOCKER_HOST=unix:///var/run/docker.sock
TRAEFIK_NETWORK=traefik-public
BASE_DOMAIN=cyberforge.io          # or localhost for dev

# Deployment
DEPLOYMENT_MODE=cloud              # or self-hosted
```

## Running Locally

```bash
# Start platform dependencies (Phase 1 — Traefik added in Phase 3)
docker compose up -d postgres redis

# Backend
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload

# After adding/changing a model — generate a new migration
# alembic revision --autogenerate -m "describe the change"
# alembic upgrade head

# Frontend
cd frontend && npm install && npm run dev
```

## Testing

```bash
# Create test database (first time only)
docker compose exec postgres psql -U cyberforge -c "CREATE DATABASE cyberforge_test;"

# All tests
pytest

# Specific module
pytest tests/modules/agent/ -v

# E2E (requires Docker)
pytest tests/e2e/ -v --timeout=120
```

## Generator Module (Phase 2)

See [docs/superpowers/specs/2026-04-03-phase2-generator-design.md](docs/superpowers/specs/2026-04-03-phase2-generator-design.md) for the full spec.

### Template Injection Pattern
Templates use `# CF_INJECT: <vuln_id>` markers. `VulnInjector` replaces the marker line with the content of `templates/<app_type>/vulns/<vuln_id>.py`. Never use patch files or git tooling.

```python
# Example marker in base template
@router.get("/accounts/{account_id}")
async def get_account(...):
    # CF_INJECT: bola    ← this line is replaced by vulns/bola.py content
    ...
```

### LOCKED DESIGN PRINCIPLE: Vulnerabilities Are Structural Posture Failures

**This principle cannot be overridden. It governs every template, every snippet, and every AI variation call.**

Every vulnerability injected into a generated environment must look exactly like code a real developer would have written — a mistake, an oversight, a shortcut. It must NOT look like sabotage, a backdoor, or an intentional exploit. A reviewer reading the code should not be able to tell the difference between the vulnerability and normal application code without running a security scanner against it.

This is the difference between CyberForge and a CTF challenge. CTF challenges plant traps. CyberForge generates posture failures — the kind of mistakes that exist in real production systems because developers prioritized speed, didn't know better, or followed a bad pattern from Stack Overflow. The vulnerability must be the natural consequence of the code, not something grafted on top of it.

When writing or reviewing a vulnerability snippet, ask: "Could a competent developer have written this without realizing it was a security problem?" If the answer is no, the snippet is wrong.

### LLM Customization Contract
`DomainCustomizer` sends all template files to the LLM and receives back a `{ "filename": "content" }` JSON map. The LLM renames entities, fields, and narrative strings only — it must NOT touch `CF_INJECT` markers, import statements, or function signatures.

### Generation is Async (Background Task)
`POST /environments` returns 202 immediately (status=GENERATING). Frontend polls `GET /environments/{id}`. `BackgroundTasks` used in Phase 2; Redis/Celery workers added in Phase 3.

### Line Number Tracking
`VulnInjector` returns `list[InjectionResult(vuln_type, file_path, line_number)]` after injecting. `ManifestWriter` uses these to write exact line numbers to `vulnerability_manifest`.

## Template Registry

### Supported App Domains

| Domain | Status | Primary Entity | Secondary Entity | Auth Complexity |
|---|---|---|---|---|
| `fintech` | ✅ Built | Account | Transaction | Single-tenant, role: user/admin |
| `healthcare` | ✅ Built | Record | Prescription | Single-tenant, role: patient/provider/admin |
| `ecommerce` | ✅ Built | Order | Product | Single-tenant, role: customer/seller/admin |
| `saas` | 🔄 Planned | Workspace | Subscription | **Multi-tenant**, role: owner/admin/member/viewer |

### SaaS Domain Spec (Planned)

The `saas` template models a B2B SaaS platform with multi-tenant workspace isolation. This domain is highest-priority for addition after ecommerce because it exposes the widest surface of API-level vulnerabilities in realistic form.

**Endpoints:**
- `POST/GET /workspaces` — workspace creation and listing
- `POST /workspaces/{id}/invites` — invite users to workspace
- `GET/PATCH /workspaces/{id}/settings` — workspace configuration
- `GET/POST /workspaces/{id}/members` — member management
- `GET /workspaces/{id}/subscription` — billing/plan info
- `POST /workspaces/{id}/api-keys` — API key management
- `POST /workspaces/{id}/webhooks` — webhook endpoint configuration
- `GET /workspaces/{id}/usage` — usage metrics and seat counts
- `GET /features` — feature flags per plan tier

**Realistic data:** company names, plan tiers (free/starter/pro/enterprise), seat counts, usage metrics, API key hashes, webhook URLs

**Auth complexity:** Multi-tenant by default. Every resource is scoped to a `workspace_id`. Role hierarchy: owner > admin > member > viewer. Role checks happen (or fail to happen) at the endpoint level.

**BOLA opportunities:** Cross-tenant data access via `workspace_id` path params — the most realistic and common real-world BOLA pattern in SaaS APIs.

**Business flow abuse targets:**
- Free trial extension via repeated API calls
- Seat limit bypass by directly POSTing members past the plan limit
- Plan downgrade bypass — downgrading via API while retaining pro-tier feature access
- Unlimited API key creation past plan limits

**Implementation note:** The SaaS template requires updating `VulnInjector` to handle the `workspace_id` scoping pattern in BOLA snippets differently from the single-tenant patterns used in fintech/healthcare/ecommerce.

## CLI

CyberForge ships a CLI alongside the REST API and web UI. The CLI is a first-class interface — not a thin wrapper. It must be fully usable without the web UI running.

**Entry point:** `cyberforge` (alias: `forge`)

**Implementation:** Click (command framework) + Rich (terminal output formatting)

**Location:** `cli/` directory, installable via `pip install -e .` or distributed as a binary.

### Commands

```bash
# Generate a new environment
cyberforge generate \
  --domain fintech \           # fintech | healthcare | ecommerce | saas
  --vulns BOLA,BROKEN_AUTH \   # comma-separated OWASP categories (or "all")
  --ttl 60 \                   # minutes (30 | 60 | 120 | 240)
  --traffic \                  # enable traffic simulator (default: true)
  --attacker-ratio 0.3 \       # posture/attacker traffic ratio
  --ai-variation               # enable LLM domain customization (default: true)

# List running environments
cyberforge list [--org-id <uuid>] [--status READY]

# Stop and teardown an environment
cyberforge stop <env-id>

# Trigger the red team agent against a running environment
cyberforge attack <env-id> [--hints "try SQL on the search endpoint"]

# Export the exploit report for a completed environment
cyberforge report <env-id> [--format json|pdf|text]

# Export the ground truth catalog (vulnerability manifest)
cyberforge truth <env-id>      # outputs ground_truth.json to stdout or --out <file>
```

### Auth

The CLI reads credentials from:
1. `CYBERFORGE_API_TOKEN` environment variable (preferred for CI)
2. `~/.cyberforge/config.json` (set by `cyberforge login`)

```bash
cyberforge login               # prompts for email/password, writes token to config
cyberforge logout              # removes stored token
```

### Design Constraints
- CLI makes calls to the same REST API the frontend uses — no special CLI-only endpoints
- `cyberforge truth` must never display manifest data to the agent; this constraint is API-enforced, not CLI-enforced
- Rich output includes progress spinners for long-running operations (generate, attack)
- All commands support `--json` flag for machine-readable output (CI integration)

## Key Design Decisions

1. **Modular Monolith over Microservices** — module boundaries are clean for future extraction, but we ship faster with a single deploy unit
2. **Template + LLM (not pure generation)** for MVP — reliable, testable, predictable vulnerability injection; pure LLM generation is v2
3. **Scripted playbooks + LLM payload adaptation** for agent — more reliable than fully autonomous LLM agent for MVP demos
4. **Ground truth isolation enforced at network AND code level** — agent-net prevents cheating, code convention prevents accidental manifest reads
5. **Traefik for dynamic routing** — each environment gets its own subdomain without nginx config reloads
6. **Structured LLM output (JSON map)** — LLM returns `{ filename: content }`, not free-form text. Reliable parsing, easy to test with mocks.

### LOCKED DECISION: The Agent Is Completely Black-Box

**This decision cannot be changed. It is a core product guarantee.**

The agent reasons entirely from HTTP responses — status codes, response bodies, headers, timing. It never sees the OWASP checklist, the vulnerability manifest, or the ground truth catalog during its attack run. It must discover vulnerabilities the same way a real attacker would: by probing the application and interpreting what comes back.

An agent that "knows" what to look for is not a red team agent — it is a script. The finding only has credibility if the agent discovered it independently. The moment the agent has access to the manifest (even indirectly, via a shared table, a shared service, or a network that can reach platform-net), the simulation is worthless. Every security team that uses CyberForge needs to trust that "agent found it" means something.

**Implementation constraints that must never be relaxed:**
- `app/modules/agent/` has zero imports from `app/modules/reporter/`
- No query to `vulnerability_manifest` anywhere in agent code, ever
- Agent container runs in `agent-net` with no route to `platform-net`
- OrchestratorBrain prompt contains no OWASP category names, no playbook names, no vulnerability taxonomy
- Agent receives only: `{target_url, app_type, hints[]}` — nothing else
