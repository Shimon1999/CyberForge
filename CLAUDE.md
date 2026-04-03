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
│   └── ecommerce/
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

### LLM Customization Contract
`DomainCustomizer` sends all template files to the LLM and receives back a `{ "filename": "content" }` JSON map. The LLM renames entities, fields, and narrative strings only — it must NOT touch `CF_INJECT` markers, import statements, or function signatures.

### Generation is Async (Background Task)
`POST /environments` returns 202 immediately (status=GENERATING). Frontend polls `GET /environments/{id}`. `BackgroundTasks` used in Phase 2; Redis/Celery workers added in Phase 3.

### Line Number Tracking
`VulnInjector` returns `list[InjectionResult(vuln_type, file_path, line_number)]` after injecting. `ManifestWriter` uses these to write exact line numbers to `vulnerability_manifest`.

## Key Design Decisions

1. **Modular Monolith over Microservices** — module boundaries are clean for future extraction, but we ship faster with a single deploy unit
2. **Template + LLM (not pure generation)** for MVP — reliable, testable, predictable vulnerability injection; pure LLM generation is v2
3. **Scripted playbooks + LLM payload adaptation** for agent — more reliable than fully autonomous LLM agent for MVP demos
4. **Ground truth isolation enforced at network AND code level** — agent-net prevents cheating, code convention prevents accidental manifest reads
5. **Traefik for dynamic routing** — each environment gets its own subdomain without nginx config reloads
6. **Structured LLM output (JSON map)** — LLM returns `{ filename: content }`, not free-form text. Reliable parsing, easy to test with mocks.
