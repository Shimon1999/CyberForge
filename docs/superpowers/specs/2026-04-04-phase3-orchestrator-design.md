# Phase 3: Orchestrator Module — Design Spec

## Overview

The Orchestrator takes a generated source bundle (produced by Phase 2) and turns it into a live, isolated, exploitable HTTP environment. It manages the full Docker lifecycle — build, start, health check, Traefik routing, TTL enforcement, and teardown — for each environment.

---

## Goals

- Take an environment from `COMPLETED` (bundle on disk) to `READY` (live HTTP URL) automatically after generation
- Expose each environment at `env-{id}.{BASE_DOMAIN}` — one env var switch from dev to production
- Tear down environments automatically when TTL expires
- Provide `DELETE /environments/{id}` for manual teardown
- Keep module boundaries: Generator and Orchestrator never import each other; the router pipeline coordinates them

---

## Architecture Decisions

### URL Strategy: Traefik + `lvh.me` for dev, `cyberforge.io` for prod

All environments are exposed via Traefik using subdomain routing. The subdomain format is always `env-{id}.{BASE_DOMAIN}`. For local dev, `BASE_DOMAIN=lvh.me` — a real public domain that resolves `*.lvh.me → 127.0.0.1` with no DNS or `/etc/hosts` setup. Changing to production is a single env var change.

```
Dev:  BASE_DOMAIN=lvh.me        → http://env-abc123.lvh.me
Prod: BASE_DOMAIN=cyberforge.io → https://env-abc123.cyberforge.io
```

Traefik is configured entirely via Docker container labels — no config files per environment, no Traefik API calls. This is the standard production pattern.

### Pipeline Coordination: Router-level sequential background task

The `POST /environments` router chains generation and deployment in a single background task:

```python
async def _run_pipeline(env_id, ...):
    await generator_svc.generate(...)       # GENERATING → COMPLETED
    if env.status == "COMPLETED":
        await orchestrator_svc.deploy(env_id)  # COMPLETED → BUILDING → STARTING → READY
```

Generator does not import Orchestrator. Orchestrator does not import Generator. The router owns the pipeline. When Redis workers are added in Phase 4, only this function changes.

### Docker Resource Naming: Deterministic from `env_id`

No Docker runtime state stored in DB. All resource names are derived:

```
env-{id}-net   # Docker network (isolated per environment)
env-{id}-app   # App container (generated FastAPI app)
env-{id}-db    # MockDB container (SQLite — built into app image, no separate DB)
env-{id}-img   # Docker image (built from bundle)
```

Given any `env_id`, teardown can find and remove all resources without a DB lookup. This eliminates state drift between DB and Docker.

> **Note on MockDB**: The generated templates use SQLite (`aiosqlite`) embedded in the app itself — no separate Postgres container is needed per environment. The `env-{id}-db` name is reserved for future versions but Phase 3 only runs one container (`env-{id}-app`).

### TTL Enforcement: In-process async loop (not Redis queue)

A lightweight `asyncio` task starts at app startup (via FastAPI `lifespan`) and polls every 60 seconds for expired environments. No Redis job queue in Phase 3 — that's Phase 4 when we need retry logic and horizontal scaling.

---

## File Map

**Create:**
- `app/modules/orchestrator/__init__.py`
- `app/modules/orchestrator/service.py` — `OrchestratorService`: deploy, teardown, health check
- `app/modules/orchestrator/worker.py` — `start_ttl_worker()`: async TTL enforcement loop
- `app/modules/orchestrator/dockerfile_template.py` — standard `Dockerfile` content for generated apps
- `app/modules/orchestrator/schemas.py` — `TeardownResponse`
- `tests/modules/orchestrator/test_orchestrator_service.py` — unit tests (mocked Docker SDK)

**Modify:**
- `app/modules/generator/router.py` — chain `orchestrator_svc.deploy()` after `generator_svc.generate()`
- `app/main.py` — add `lifespan` context manager, register orchestrator router
- `app/modules/orchestrator/router.py` — `DELETE /environments/{id}` endpoint
- `docker-compose.yml` — add Traefik v3 service + `platform-net` network
- `requirements.txt` — add `docker==7.1.0`

---

## Component Design

### `OrchestratorService`

```python
class OrchestratorService:
    def __init__(self, db: AsyncSession) -> None: ...

    async def deploy(self, env_id: uuid.UUID) -> None:
        """COMPLETED → BUILDING → STARTING → READY (or ERROR)"""

    async def teardown(self, env_id: uuid.UUID) -> None:
        """Any status → EXPIRED. Stops/removes containers + network + image."""

    async def _build_image(self, env_id: uuid.UUID, bundle_path: str) -> str:
        """Unzip bundle, write Dockerfile, docker build. Returns image tag."""

    async def _start_container(self, env_id: uuid.UUID, image_tag: str) -> str:
        """Create network + start app container with Traefik labels. Returns container id."""

    async def _health_check(self, env_id: uuid.UUID, url: str, timeout: int = 60) -> bool:
        """Poll GET /health every 2s until 200 or timeout."""
```

**Deploy flow (step by step):**

1. Load env from DB, assert `status == "COMPLETED"`, read `source_bundle_path`
2. Set `status = "BUILDING"`, commit
3. Unzip bundle to temp dir `tmp/env-{id}/`
4. Write `Dockerfile` to temp dir
5. `docker build -t env-{id}-img .` — blocking, run in thread executor
6. Set `status = "STARTING"`, commit
7. `docker network create env-{id}-net`
8. `docker run` with Traefik labels, connected to `env-{id}-net` and `traefik-public`
9. `_health_check(url)` — poll `http://env-{id}.{BASE_DOMAIN}/health` every 2s up to 60s
10. Set `status = "READY"`, `target_url = f"http://env-{id}.{BASE_DOMAIN}"`, `ttl_expires_at = now + ttl_minutes`, commit
11. Cleanup temp dir

Any exception at any step → `status = "ERROR"`, `error_message = str(exc)`, call `teardown()` to clean partial resources.

**Teardown flow:**

1. Stop + remove `env-{id}-app` container (ignore if not found)
2. Remove `env-{id}-img` image (ignore if not found)
3. Remove `env-{id}-net` network (ignore if not found)
4. Delete temp dir `tmp/env-{id}/` if exists
5. Set `status = "EXPIRED"`, `target_url = None`, commit

All Docker ops are wrapped in `try/except` — teardown never raises, it always completes cleanup.

### `dockerfile_template.py`

One standard Dockerfile for all generated apps:

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY app/ .
RUN pip install --no-cache-dir fastapi uvicorn[standard] sqlalchemy aiosqlite passlib[bcrypt] PyJWT httpx
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
```

A `/health` route is added to each generated app's `main.py` by the BundleBuilder in Phase 3 (small addition to existing `bundle_builder.py`).

### Traefik container labels (applied to `env-{id}-app`)

```python
labels = {
    "traefik.enable": "true",
    f"traefik.http.routers.{safe_id}.rule": f"Host(`env-{env_id}.{settings.base_domain}`)",
    f"traefik.http.routers.{safe_id}.entrypoints": "web",
    f"traefik.http.services.{safe_id}.loadbalancer.server.port": "8080",
}
```

(`safe_id` = `env_id` with hyphens replaced by underscores for Traefik router name compatibility)

### `worker.py` — TTL enforcement

```python
async def start_ttl_worker(app: FastAPI) -> None:
    """Runs as FastAPI lifespan background task. Checks every 60s."""
    while True:
        await asyncio.sleep(60)
        async with get_session() as db:
            expired = await db.execute(
                select(Environment).where(
                    Environment.ttl_expires_at < func.now(),
                    Environment.status.notin_(["EXPIRED", "ERROR"])
                )
            )
            for env in expired.scalars():
                svc = OrchestratorService(db)
                await svc.teardown(env.id)
```

### `docker-compose.yml` additions

```yaml
traefik:
  image: traefik:v3.0
  command:
    - "--providers.docker=true"
    - "--providers.docker.exposedbydefault=false"
    - "--providers.docker.network=traefik-public"
    - "--entrypoints.web.address=:80"
  ports:
    - "80:80"
  volumes:
    - "/var/run/docker.sock:/var/run/docker.sock:ro"
  networks:
    - traefik-public
    - platform-net

networks:
  platform-net:
    name: platform-net
  traefik-public:
    name: traefik-public
```

Postgres and Redis also join `platform-net`. The FastAPI service (run locally with `uvicorn`) connects to `platform-net` via the Docker socket.

---

## Router

```
DELETE /environments/{id}  → teardown + 204
```

The existing `GET /environments/{id}` and `GET /environments` are already in the generator router and stay there — the orchestrator only adds `DELETE`.

---

## BundleBuilder change (minor)

Add a `/health` endpoint to each generated app's `main.py` content in `BundleBuilder._postman()` — actually, the health route is injected into the base `main.py` template rather than BundleBuilder. The `templates/*/base/main.py` files each get:

```python
@app.get("/health")
async def health():
    return {"status": "ok"}
```

This is a one-line addition to each of the 3 existing `main.py` template files.

---

## Testing

### Unit tests (`test_orchestrator_service.py`)

All Docker SDK calls are mocked via `unittest.mock`. Tests assert:

- `deploy()` transitions status correctly: BUILDING → STARTING → READY
- `deploy()` sets `target_url` and `ttl_expires_at`
- `deploy()` sets status=ERROR and calls teardown on any Docker exception
- `teardown()` calls stop/remove on correct container + network + image names
- `teardown()` does not raise if containers don't exist (graceful cleanup)
- Container labels include correct Traefik routing rule

### Integration test (optional, `@pytest.mark.docker`)

Skipped unless `DOCKER_INTEGRATION=1` env var is set. Creates a real container from `python:3.11-slim` with a trivial `/health` endpoint, asserts health check passes, asserts teardown removes all resources.

---

## Environment Variables

```
# Already in config.py
DOCKER_HOST=unix:///var/run/docker.sock
BASE_DOMAIN=lvh.me              # dev default
DEPLOYMENT_MODE=cloud           # cloud | self-hosted
```

No new env vars needed.

---

## Status Flow (complete, end-to-end)

```
POST /environments
    │
    ├─► Create env row (GENERATING)
    ├─► BackgroundTask: _run_pipeline()
    │       ├─► GeneratorService.generate()
    │       │       GENERATING → COMPLETED  (bundle on disk)
    │       │
    │       └─► OrchestratorService.deploy()
    │               COMPLETED → BUILDING   (docker build)
    │               BUILDING  → STARTING   (container running, health check)
    │               STARTING  → READY      (200 from /health, target_url set)
    │
    └─► Frontend polls GET /environments/{id} every 2s
            sees status transitions in real time
            on READY: shows target_url + LAUNCH ATTACK button

TTL worker (every 60s):
    READY/ATTACKING + ttl_expires_at < now → EXPIRED (teardown)

DELETE /environments/{id}:
    any status → EXPIRED (teardown)
```

---

## Key Invariants Preserved

1. `agent` module never reads `vulnerability_manifest` — unchanged
2. Generator and Orchestrator never import each other — router coordinates
3. All Docker resource names are deterministic from `env_id`
4. Teardown never raises — always cleans up what it can
5. All config via env vars — no hardcoded domains, ports, or credentials
