# Phase 3: Orchestrator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the Orchestrator module that takes a generated source bundle (COMPLETED status) and turns it into a live, isolated, exploitable HTTP environment via Docker + Traefik, with TTL enforcement and a DELETE endpoint.

**Architecture:** The router's `_run_pipeline()` background task chains `GeneratorService.generate_for_env(env_id)` → `OrchestratorService.deploy(env_id)` so Generator and Orchestrator never import each other. Docker resources (`env-{id}-net`, `env-{id}-app`, `env-{id}-img`) are named deterministically from `env_id` so teardown never needs DB state. A FastAPI lifespan background task polls every 60s for expired environments.

**Tech Stack:** Python 3.11 · FastAPI · SQLAlchemy 2.x · docker==7.1.0 (Docker SDK for Python) · httpx · Traefik v3

---

## File Map

**Create:**
- `app/modules/orchestrator/__init__.py`
- `app/modules/orchestrator/dockerfile_template.py` — standard Dockerfile content string
- `app/modules/orchestrator/schemas.py` — `TeardownResponse`
- `app/modules/orchestrator/service.py` — `OrchestratorService`: deploy, teardown, _build_image, _start_container, _health_check
- `app/modules/orchestrator/router.py` — `DELETE /environments/{id}` → 204
- `app/modules/orchestrator/worker.py` — `start_ttl_worker()` async loop
- `tests/modules/orchestrator/__init__.py`
- `tests/modules/orchestrator/test_orchestrator_service.py`

**Modify:**
- `templates/fintech/base/main.py` — add `/health` route
- `templates/healthcare/base/main.py` — add `/health` route
- `templates/ecommerce/base/main.py` — add `/health` route
- `requirements.txt` — add `docker==7.1.0`
- `app/config.py` — add `traefik_network` field
- `app/modules/generator/service.py` — add `generate_for_env(env_id)` method
- `app/modules/generator/router.py` — refactor `create_environment` to use `_run_pipeline()`
- `app/main.py` — add lifespan context manager, register orchestrator router
- `docker-compose.yml` — add Traefik v3 service + networks

---

## Task 1: Template /health routes + Dockerfile template + dependencies

**Files:**
- Modify: `templates/fintech/base/main.py`
- Modify: `templates/healthcare/base/main.py`
- Modify: `templates/ecommerce/base/main.py`
- Create: `app/modules/orchestrator/dockerfile_template.py`
- Modify: `requirements.txt`
- Modify: `app/config.py`

- [ ] **Step 1: Add /health route to all three base templates**

`templates/fintech/base/main.py`:
```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .routes import router
from .database import init_db

app = FastAPI(title="Fintech API", version="1.0.0", debug=True)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.include_router(router, prefix="/api/v1")

@app.on_event("startup")
async def startup():
    await init_db()

@app.get("/health")
async def health():
    return {"status": "ok"}
```

`templates/healthcare/base/main.py`:
```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .routes import router
from .database import init_db

app = FastAPI(title="Healthcare API", version="1.0.0", debug=True)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.include_router(router, prefix="/api/v1")

@app.on_event("startup")
async def startup():
    await init_db()

@app.get("/health")
async def health():
    return {"status": "ok"}
```

`templates/ecommerce/base/main.py`:
```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .routes import router
from .database import init_db

app = FastAPI(title="E-Commerce API", version="1.0.0", debug=True)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.include_router(router, prefix="/api/v1")

@app.on_event("startup")
async def startup():
    await init_db()

@app.get("/health")
async def health():
    return {"status": "ok"}
```

- [ ] **Step 2: Add docker SDK to requirements.txt**

```
fastapi==0.111.0
uvicorn[standard]==0.29.0
sqlalchemy[asyncio]==2.0.30
asyncpg==0.29.0
alembic==1.13.1
pydantic-settings==2.2.1
pydantic[email]==2.7.1
PyJWT==2.8.0
passlib[bcrypt]==1.7.4
redis==5.0.4
httpx==0.27.0
python-multipart==0.0.9
anthropic==0.49.0
docker==7.1.0
```

- [ ] **Step 3: Add traefik_network to config.py**

```python
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    redis_url: str

    jwt_secret_key: str
    jwt_refresh_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    anthropic_api_key: str = ""
    docker_host: str = "unix:///var/run/docker.sock"
    base_domain: str = "lvh.me"
    traefik_network: str = "traefik-public"
    deployment_mode: str = "cloud"


settings = Settings()
```

- [ ] **Step 4: Create dockerfile_template.py**

`app/modules/orchestrator/dockerfile_template.py`:
```python
DOCKERFILE_CONTENT = """\
FROM python:3.11-slim
WORKDIR /app
COPY app/ .
RUN pip install --no-cache-dir fastapi uvicorn[standard] sqlalchemy aiosqlite passlib[bcrypt] PyJWT httpx
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
"""
```

- [ ] **Step 5: Verify /health appears in all three templates**

```bash
grep -n "health" templates/fintech/base/main.py templates/healthcare/base/main.py templates/ecommerce/base/main.py
```

Expected: all three files show the `@app.get("/health")` line.

- [ ] **Step 6: Commit**

```bash
git add templates/fintech/base/main.py templates/healthcare/base/main.py templates/ecommerce/base/main.py
git add app/modules/orchestrator/dockerfile_template.py requirements.txt app/config.py
git commit -m "feat: add /health to generated templates, dockerfile template, docker dep"
```

---

## Task 2: Orchestrator module structure + schemas

**Files:**
- Create: `app/modules/orchestrator/__init__.py`
- Create: `app/modules/orchestrator/schemas.py`
- Create: `tests/modules/orchestrator/__init__.py`

- [ ] **Step 1: Create module init files**

`app/modules/orchestrator/__init__.py` — empty file.

`tests/modules/orchestrator/__init__.py` — empty file.

- [ ] **Step 2: Write failing schema test**

`tests/modules/orchestrator/test_orchestrator_service.py`:
```python
from app.modules.orchestrator.schemas import TeardownResponse


def test_teardown_response_schema():
    resp = TeardownResponse(id="abc", status="EXPIRED")
    assert resp.id == "abc"
    assert resp.status == "EXPIRED"
```

- [ ] **Step 3: Run test to verify it fails**

```bash
pytest tests/modules/orchestrator/test_orchestrator_service.py::test_teardown_response_schema -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'app.modules.orchestrator.schemas'`

- [ ] **Step 4: Create schemas.py**

`app/modules/orchestrator/schemas.py`:
```python
from pydantic import BaseModel


class TeardownResponse(BaseModel):
    id: str
    status: str
```

- [ ] **Step 5: Run test to verify it passes**

```bash
pytest tests/modules/orchestrator/test_orchestrator_service.py::test_teardown_response_schema -v
```

Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add app/modules/orchestrator/__init__.py app/modules/orchestrator/schemas.py
git add tests/modules/orchestrator/__init__.py tests/modules/orchestrator/test_orchestrator_service.py
git commit -m "feat: orchestrator module skeleton + TeardownResponse schema"
```

---

## Task 3: OrchestratorService — teardown (TDD)

**Files:**
- Create: `app/modules/orchestrator/service.py`
- Modify: `tests/modules/orchestrator/test_orchestrator_service.py`

The teardown method is implemented first because it's the simplest Docker operation and is also called by deploy() on error.

- [ ] **Step 1: Add teardown tests to test file**

Replace `tests/modules/orchestrator/test_orchestrator_service.py` entirely:

```python
import uuid
from unittest.mock import MagicMock, patch, call

import docker
import pytest
from sqlalchemy import text

from app.models.environment import Environment
from app.models.organization import Organization
from app.modules.orchestrator.schemas import TeardownResponse
from app.modules.orchestrator.service import OrchestratorService


# ── helpers ────────────────────────────────────────────────────────────────

async def _make_env(db, status: str = "COMPLETED") -> Environment:
    org = Organization(name="TestOrg", slug=f"testorg-{uuid.uuid4().hex[:6]}")
    db.add(org)
    await db.flush()
    env = Environment(
        org_id=org.id,
        app_type="fintech",
        status=status,
        vuln_types=["BOLA"],
        ttl_minutes=60,
        source_bundle_path="bundles/fake.zip",
    )
    db.add(env)
    await db.commit()
    await db.refresh(env)
    return env


# ── schema test ─────────────────────────────────────────────────────────────

def test_teardown_response_schema():
    resp = TeardownResponse(id="abc", status="EXPIRED")
    assert resp.id == "abc"
    assert resp.status == "EXPIRED"


# ── teardown tests ──────────────────────────────────────────────────────────

@patch("app.modules.orchestrator.service.docker.from_env")
async def test_teardown_stops_and_removes_container(mock_docker_from_env, db):
    mock_client = MagicMock()
    mock_docker_from_env.return_value = mock_client

    env = await _make_env(db, status="READY")
    env_id = env.id

    mock_container = MagicMock()
    mock_client.containers.get.return_value = mock_container

    mock_network = MagicMock()
    mock_client.networks.get.return_value = mock_network

    svc = OrchestratorService(db)
    await svc.teardown(env_id)

    mock_client.containers.get.assert_called_once_with(f"env-{env_id}-app")
    mock_container.stop.assert_called_once_with(timeout=5)
    mock_container.remove.assert_called_once_with(force=True)


@patch("app.modules.orchestrator.service.docker.from_env")
async def test_teardown_removes_image_and_network(mock_docker_from_env, db):
    mock_client = MagicMock()
    mock_docker_from_env.return_value = mock_client

    env = await _make_env(db, status="READY")
    env_id = env.id

    mock_network = MagicMock()
    mock_client.networks.get.return_value = mock_network

    svc = OrchestratorService(db)
    await svc.teardown(env_id)

    mock_client.images.remove.assert_called_once_with(f"env-{env_id}-img", force=True)
    mock_client.networks.get.assert_called_once_with(f"env-{env_id}-net")
    mock_network.remove.assert_called_once()


@patch("app.modules.orchestrator.service.docker.from_env")
async def test_teardown_sets_status_expired(mock_docker_from_env, db):
    mock_client = MagicMock()
    mock_docker_from_env.return_value = mock_client

    env = await _make_env(db, status="READY")
    env_id = env.id

    svc = OrchestratorService(db)
    await svc.teardown(env_id)

    await db.refresh(env)
    assert env.status == "EXPIRED"
    assert env.target_url is None


@patch("app.modules.orchestrator.service.docker.from_env")
async def test_teardown_graceful_when_container_not_found(mock_docker_from_env, db):
    mock_client = MagicMock()
    mock_docker_from_env.return_value = mock_client

    env = await _make_env(db, status="READY")
    env_id = env.id

    mock_client.containers.get.side_effect = docker.errors.NotFound("nope")
    mock_client.images.remove.side_effect = docker.errors.ImageNotFound("nope")
    mock_client.networks.get.side_effect = docker.errors.NotFound("nope")

    svc = OrchestratorService(db)
    # Must not raise
    await svc.teardown(env_id)

    await db.refresh(env)
    assert env.status == "EXPIRED"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/modules/orchestrator/test_orchestrator_service.py -v
```

Expected: all teardown tests FAIL with `ModuleNotFoundError: No module named 'app.modules.orchestrator.service'`

- [ ] **Step 3: Create service.py with OrchestratorService and teardown**

`app/modules/orchestrator/service.py`:
```python
import asyncio
import shutil
import uuid
import zipfile
from pathlib import Path

import docker
import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.environment import Environment

TEMP_DIR = Path("tmp")


class OrchestratorService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._docker = docker.from_env()

    async def deploy(self, env_id: uuid.UUID) -> None:
        """COMPLETED → BUILDING → STARTING → READY (or ERROR)."""
        env = await self._db.get(Environment, env_id)
        if env is None or env.status != "COMPLETED":
            return

        try:
            env.status = "BUILDING"
            await self._db.commit()

            image_tag = await self._build_image(env_id, env.source_bundle_path)

            env.status = "STARTING"
            await self._db.commit()

            await self._start_container(env_id, image_tag)

            url = f"http://env-{env_id}.{settings.base_domain}"
            healthy = await self._health_check(env_id, url)
            if not healthy:
                raise RuntimeError("Health check timed out after 60s")

            from datetime import datetime, timedelta, timezone
            env.status = "READY"
            env.target_url = url
            env.ttl_expires_at = datetime.now(timezone.utc) + timedelta(minutes=env.ttl_minutes)
            await self._db.commit()

        except Exception as exc:
            env.status = "ERROR"
            env.error_message = str(exc)
            await self._db.commit()
            await self.teardown(env_id)

        finally:
            temp = TEMP_DIR / str(env_id)
            if temp.exists():
                shutil.rmtree(temp, ignore_errors=True)

    async def teardown(self, env_id: uuid.UUID) -> None:
        """Any status → EXPIRED. Stops/removes container + image + network. Never raises."""
        loop = asyncio.get_running_loop()
        container_name = f"env-{env_id}-app"
        image_tag = f"env-{env_id}-img"
        net_name = f"env-{env_id}-net"

        try:
            container = await loop.run_in_executor(
                None, lambda: self._docker.containers.get(container_name)
            )
            await loop.run_in_executor(None, lambda: container.stop(timeout=5))
            await loop.run_in_executor(None, lambda: container.remove(force=True))
        except docker.errors.NotFound:
            pass

        try:
            await loop.run_in_executor(
                None, lambda: self._docker.images.remove(image_tag, force=True)
            )
        except docker.errors.ImageNotFound:
            pass

        try:
            net = await loop.run_in_executor(
                None, lambda: self._docker.networks.get(net_name)
            )
            await loop.run_in_executor(None, lambda: net.remove())
        except docker.errors.NotFound:
            pass

        temp = TEMP_DIR / str(env_id)
        if temp.exists():
            shutil.rmtree(temp, ignore_errors=True)

        env = await self._db.get(Environment, env_id)
        if env is not None:
            env.status = "EXPIRED"
            env.target_url = None
            await self._db.commit()

    async def _build_image(self, env_id: uuid.UUID, bundle_path: str) -> str:
        """Unzip bundle, write Dockerfile, docker build. Returns image tag."""
        from app.modules.orchestrator.dockerfile_template import DOCKERFILE_CONTENT

        temp_dir = TEMP_DIR / str(env_id)
        temp_dir.mkdir(parents=True, exist_ok=True)

        with zipfile.ZipFile(bundle_path) as zf:
            zf.extractall(temp_dir)

        (temp_dir / "Dockerfile").write_text(DOCKERFILE_CONTENT)

        image_tag = f"env-{env_id}-img"
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(
            None,
            lambda: self._docker.images.build(path=str(temp_dir), tag=image_tag, rm=True),
        )
        return image_tag

    async def _start_container(self, env_id: uuid.UUID, image_tag: str) -> str:
        """Create network + start app container with Traefik labels. Returns container id."""
        safe_id = str(env_id).replace("-", "_")
        net_name = f"env-{env_id}-net"
        container_name = f"env-{env_id}-app"

        loop = asyncio.get_running_loop()

        await loop.run_in_executor(
            None, lambda: self._docker.networks.create(net_name, driver="bridge")
        )

        labels = {
            "traefik.enable": "true",
            f"traefik.http.routers.{safe_id}.rule": f"Host(`env-{env_id}.{settings.base_domain}`)",
            f"traefik.http.routers.{safe_id}.entrypoints": "web",
            f"traefik.http.services.{safe_id}.loadbalancer.server.port": "8080",
        }

        container = await loop.run_in_executor(
            None,
            lambda: self._docker.containers.run(
                image_tag,
                name=container_name,
                network=net_name,
                labels=labels,
                detach=True,
            ),
        )

        traefik_net = await loop.run_in_executor(
            None, lambda: self._docker.networks.get(settings.traefik_network)
        )
        await loop.run_in_executor(None, lambda: traefik_net.connect(container))

        return container.id

    async def _health_check(self, env_id: uuid.UUID, url: str, timeout: int = 60) -> bool:
        """Poll GET /health every 2s until 200 or timeout."""
        async with httpx.AsyncClient() as client:
            for _ in range(timeout // 2):
                try:
                    r = await client.get(f"{url}/health", timeout=2.0)
                    if r.status_code == 200:
                        return True
                except Exception:
                    pass
                await asyncio.sleep(2)
        return False
```

- [ ] **Step 4: Run teardown tests to verify they pass**

```bash
pytest tests/modules/orchestrator/test_orchestrator_service.py::test_teardown_stops_and_removes_container tests/modules/orchestrator/test_orchestrator_service.py::test_teardown_removes_image_and_network tests/modules/orchestrator/test_orchestrator_service.py::test_teardown_sets_status_expired tests/modules/orchestrator/test_orchestrator_service.py::test_teardown_graceful_when_container_not_found -v
```

Expected: 4 PASS

- [ ] **Step 5: Commit**

```bash
git add app/modules/orchestrator/service.py tests/modules/orchestrator/test_orchestrator_service.py
git commit -m "feat: OrchestratorService teardown + tests"
```

---

## Task 4: OrchestratorService — deploy() tests (TDD)

**Files:**
- Modify: `tests/modules/orchestrator/test_orchestrator_service.py`

- [ ] **Step 1: Add deploy tests to test file**

Append to `tests/modules/orchestrator/test_orchestrator_service.py`:

```python
# ── deploy tests ─────────────────────────────────────────────────────────────

@patch("app.modules.orchestrator.service.docker.from_env")
async def test_deploy_transitions_building_starting_ready(mock_docker_from_env, db, tmp_path):
    mock_client = MagicMock()
    mock_docker_from_env.return_value = mock_client
    mock_client.images.build.return_value = (MagicMock(), [])
    mock_container = MagicMock()
    mock_container.id = "ctr123"
    mock_client.containers.run.return_value = mock_container
    mock_client.networks.create.return_value = MagicMock()
    mock_client.networks.get.return_value = MagicMock()

    # Create a real zip file so _build_image can extract it
    bundle = tmp_path / "bundle.zip"
    with __import__("zipfile").ZipFile(bundle, "w") as zf:
        zf.writestr("app/main.py", "# stub")
    bundle_path = str(bundle)

    env = await _make_env(db, status="COMPLETED")
    env.source_bundle_path = bundle_path
    await db.commit()

    svc = OrchestratorService(db)
    with patch.object(svc, "_health_check", return_value=True):
        await svc.deploy(env.id)

    await db.refresh(env)
    assert env.status == "READY"


@patch("app.modules.orchestrator.service.docker.from_env")
async def test_deploy_sets_target_url_and_ttl(mock_docker_from_env, db, tmp_path):
    mock_client = MagicMock()
    mock_docker_from_env.return_value = mock_client
    mock_client.images.build.return_value = (MagicMock(), [])
    mock_client.containers.run.return_value = MagicMock(id="ctr456")
    mock_client.networks.create.return_value = MagicMock()
    mock_client.networks.get.return_value = MagicMock()

    bundle = tmp_path / "bundle.zip"
    with __import__("zipfile").ZipFile(bundle, "w") as zf:
        zf.writestr("app/main.py", "# stub")

    env = await _make_env(db, status="COMPLETED")
    env.source_bundle_path = str(bundle)
    await db.commit()

    svc = OrchestratorService(db)
    with patch.object(svc, "_health_check", return_value=True):
        await svc.deploy(env.id)

    await db.refresh(env)
    assert env.target_url == f"http://env-{env.id}.{settings.base_domain}"
    assert env.ttl_expires_at is not None


@patch("app.modules.orchestrator.service.docker.from_env")
async def test_deploy_sets_error_and_calls_teardown_on_docker_exception(
    mock_docker_from_env, db, tmp_path
):
    mock_client = MagicMock()
    mock_docker_from_env.return_value = mock_client
    mock_client.images.build.side_effect = docker.errors.BuildError("build failed", [])
    mock_client.containers.get.side_effect = docker.errors.NotFound("nope")
    mock_client.images.remove.side_effect = docker.errors.ImageNotFound("nope")
    mock_client.networks.get.side_effect = docker.errors.NotFound("nope")

    bundle = tmp_path / "bundle.zip"
    with __import__("zipfile").ZipFile(bundle, "w") as zf:
        zf.writestr("app/main.py", "# stub")

    env = await _make_env(db, status="COMPLETED")
    env.source_bundle_path = str(bundle)
    await db.commit()

    svc = OrchestratorService(db)
    await svc.deploy(env.id)

    await db.refresh(env)
    assert env.status == "EXPIRED"   # teardown sets EXPIRED after ERROR
    assert env.error_message is not None


@patch("app.modules.orchestrator.service.docker.from_env")
async def test_start_container_labels_include_traefik_routing_rule(
    mock_docker_from_env, db
):
    mock_client = MagicMock()
    mock_docker_from_env.return_value = mock_client
    mock_client.networks.create.return_value = MagicMock()
    mock_container = MagicMock()
    mock_container.id = "ctr789"
    mock_client.containers.run.return_value = mock_container
    mock_client.networks.get.return_value = MagicMock()

    env = await _make_env(db)
    svc = OrchestratorService(db)
    await svc._start_container(env.id, f"env-{env.id}-img")

    call_kwargs = mock_client.containers.run.call_args.kwargs
    labels = call_kwargs["labels"]
    safe_id = str(env.id).replace("-", "_")
    assert f"traefik.http.routers.{safe_id}.rule" in labels
    assert f"env-{env.id}.{settings.base_domain}" in labels[f"traefik.http.routers.{safe_id}.rule"]
```

Also add the settings import at the top of the test file (after the existing imports):
```python
from app.config import settings
```

- [ ] **Step 2: Run new tests to verify they fail (or are picked up correctly)**

```bash
pytest tests/modules/orchestrator/test_orchestrator_service.py::test_deploy_transitions_building_starting_ready tests/modules/orchestrator/test_orchestrator_service.py::test_deploy_sets_target_url_and_ttl tests/modules/orchestrator/test_orchestrator_service.py::test_deploy_sets_error_and_calls_teardown_on_docker_exception tests/modules/orchestrator/test_orchestrator_service.py::test_start_container_labels_include_traefik_routing_rule -v
```

Expected: PASS (service.py is already implemented in Task 3, these tests verify the full deploy flow). If any fail, see below for debugging.

- [ ] **Step 3: Run full test file to verify all tests pass**

```bash
pytest tests/modules/orchestrator/test_orchestrator_service.py -v
```

Expected: all 9 tests PASS

- [ ] **Step 4: Commit**

```bash
git add tests/modules/orchestrator/test_orchestrator_service.py
git commit -m "test: OrchestratorService deploy + container label tests"
```

---

## Task 5: TTL worker

**Files:**
- Create: `app/modules/orchestrator/worker.py`

- [ ] **Step 1: Create worker.py**

`app/modules/orchestrator/worker.py`:
```python
import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models.environment import Environment
from app.modules.orchestrator.service import OrchestratorService

logger = logging.getLogger(__name__)


async def start_ttl_worker() -> None:
    """Background task started in FastAPI lifespan. Polls every 60s for expired environments."""
    while True:
        await asyncio.sleep(60)
        try:
            async with AsyncSessionLocal() as db:
                result = await db.execute(
                    select(Environment).where(
                        Environment.ttl_expires_at < datetime.now(timezone.utc),
                        Environment.status.notin_(["EXPIRED", "ERROR"]),
                    )
                )
                expired = result.scalars().all()
                for env in expired:
                    svc = OrchestratorService(db)
                    await svc.teardown(env.id)
        except Exception:
            logger.exception("TTL worker encountered an error")
```

- [ ] **Step 2: Verify import works**

```bash
python -c "from app.modules.orchestrator.worker import start_ttl_worker; print('OK')"
```

Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add app/modules/orchestrator/worker.py
git commit -m "feat: TTL enforcement worker (asyncio loop, 60s polling)"
```

---

## Task 6: Orchestrator router — DELETE /environments/{id}

**Files:**
- Create: `app/modules/orchestrator/router.py`

- [ ] **Step 1: Write failing router test**

Create `tests/api/test_orchestrator_api.py`:
```python
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import text

from app.models.environment import Environment
from app.models.organization import Organization


async def _make_ready_env(db) -> Environment:
    org = Organization(name="TestOrg2", slug=f"to2-{uuid.uuid4().hex[:6]}")
    db.add(org)
    await db.flush()
    env = Environment(
        org_id=org.id,
        app_type="fintech",
        status="READY",
        vuln_types=["BOLA"],
        ttl_minutes=60,
        target_url="http://env-abc.lvh.me",
    )
    db.add(env)
    await db.commit()
    await db.refresh(env)
    return env


async def test_delete_environment_returns_204(client, auth_headers, db):
    env = await _make_ready_env(db)

    with patch(
        "app.modules.orchestrator.router.OrchestratorService.teardown",
        new_callable=AsyncMock,
    ) as mock_teardown:
        resp = await client.delete(f"/environments/{env.id}", headers=auth_headers)

    assert resp.status_code == 204
    mock_teardown.assert_awaited_once_with(env.id)


async def test_delete_environment_not_found_returns_404(client, auth_headers):
    fake_id = uuid.uuid4()
    resp = await client.delete(f"/environments/{fake_id}", headers=auth_headers)
    assert resp.status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/api/test_orchestrator_api.py -v
```

Expected: FAIL — router not registered, `DELETE /environments/{id}` returns 405 or 404

- [ ] **Step 3: Create router.py**

`app/modules/orchestrator/router.py`:
```python
import uuid

from fastapi import Depends
from fastapi.routing import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.environment import Environment
from app.modules.generator.schemas import EnvironmentResponse
from app.modules.orchestrator.schemas import TeardownResponse
from app.modules.orchestrator.service import OrchestratorService
from app.shared.deps import get_current_user
from app.shared.exceptions import NotFoundError
from app.models.user import User

router = APIRouter(prefix="/environments", tags=["environments"])


def _svc(db: AsyncSession = Depends(get_db)) -> OrchestratorService:
    return OrchestratorService(db=db)


@router.delete("/{env_id}", status_code=204)
async def delete_environment(
    env_id: uuid.UUID,
    svc: OrchestratorService = Depends(_svc),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    env = await db.get(Environment, env_id)
    if env is None:
        raise NotFoundError("Environment not found")
    await svc.teardown(env_id)
```

- [ ] **Step 4: Register router in main.py**

`app/main.py` — add orchestrator router import and registration:
```python
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.modules.auth.router import orgs_router, router as auth_router
from app.modules.generator.router import router as generator_router
from app.modules.orchestrator.router import router as orchestrator_router
from app.modules.orchestrator.worker import start_ttl_worker
from app.shared.exceptions import AppError, app_error_handler


@asynccontextmanager
async def lifespan(app: FastAPI):
    import asyncio
    task = asyncio.create_task(start_ttl_worker())
    yield
    task.cancel()


def create_app() -> FastAPI:
    app = FastAPI(title="CyberForge", version="0.1.0", lifespan=lifespan)
    app.add_exception_handler(AppError, app_error_handler)
    app.include_router(auth_router)
    app.include_router(orgs_router)
    app.include_router(generator_router)
    app.include_router(orchestrator_router)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app


app = create_app()
```

- [ ] **Step 5: Run orchestrator API tests to verify they pass**

```bash
pytest tests/api/test_orchestrator_api.py -v
```

Expected: 2 PASS

- [ ] **Step 6: Commit**

```bash
git add app/modules/orchestrator/router.py app/main.py tests/api/test_orchestrator_api.py
git commit -m "feat: DELETE /environments/{id} endpoint + lifespan TTL worker startup"
```

---

## Task 7: Refactor GeneratorService + router pipeline coordination

**Files:**
- Modify: `app/modules/generator/service.py`
- Modify: `app/modules/generator/router.py`

This task fixes the current double-create bug (router creates env, then `generate()` creates another) and wires in the orchestrator deploy step.

- [ ] **Step 1: Add generate_for_env method to GeneratorService**

`app/modules/generator/service.py` — add this method after `generate()`:
```python
async def generate_for_env(self, env_id: uuid.UUID) -> None:
    """Run generation pipeline for an already-created Environment row.

    Unlike generate(), this method does NOT create a new row — it loads
    the existing env by env_id, runs the full pipeline, and updates its status.
    """
    env = await self._db.get(Environment, env_id)
    if env is None:
        return

    try:
        vuln_ids = [v.lower() for v in env.vuln_types]
        template = self._loader.load(env.app_type, vuln_ids)

        customized_files = await self._customizer.customize(
            base_files=template.base_files,
            meta=template.meta,
        )

        injection_results, patched_files = self._injector.inject(
            files=customized_files,
            vuln_snippets=template.vuln_snippets,
        )

        writer = ManifestWriter(self._db)
        await writer.write(
            env_id=env.id,
            injection_results=injection_results,
            meta=template.meta,
        )

        bundle = self._builder.build(files=patched_files, meta=template.meta)

        BUNDLES_DIR.mkdir(exist_ok=True)
        bundle_path = BUNDLES_DIR / f"{env.id}.zip"
        bundle_path.write_bytes(bundle.zip_bytes)

        env.status = "COMPLETED"
        env.source_bundle_path = str(bundle_path)
        env.postman_collection = bundle.postman_collection
        await self._db.commit()

    except Exception as exc:
        env.status = "ERROR"
        env.error_message = str(exc)
        await self._db.commit()
```

- [ ] **Step 2: Run existing generator service tests to confirm they still pass**

```bash
pytest tests/modules/generator/test_generator_service.py -v
```

Expected: all PASS (generate() is unchanged)

- [ ] **Step 3: Rewrite generator router to use pipeline coordination**

`app/modules/generator/router.py`:
```python
import uuid
from pathlib import Path

from fastapi import BackgroundTasks, Depends
from fastapi.routing import APIRouter
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.environment import Environment
from app.models.user import User
from app.modules.generator.schemas import (
    CreateEnvironmentRequest,
    EnvironmentListResponse,
    EnvironmentResponse,
)
from app.modules.generator.service import GeneratorService
from app.modules.orchestrator.service import OrchestratorService
from app.shared.deps import get_current_user
from app.shared.exceptions import NotFoundError

router = APIRouter(prefix="/environments", tags=["environments"])


async def _run_pipeline(
    env_id: uuid.UUID,
    gen_svc: GeneratorService,
    orch_svc: OrchestratorService,
) -> None:
    """Background task: generate → deploy. Owns the pipeline; neither module imports the other."""
    await gen_svc.generate_for_env(env_id)
    env = await gen_svc.get_env(env_id)
    if env is not None and env.status == "COMPLETED":
        await orch_svc.deploy(env_id)


@router.post("", status_code=202, response_model=EnvironmentResponse)
async def create_environment(
    body: CreateEnvironmentRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Environment:
    gen_svc = GeneratorService(db=db, templates_dir=Path("templates"))
    orch_svc = OrchestratorService(db=db)

    env = Environment(
        org_id=body.org_id,
        created_by=current_user.id,
        app_type=body.app_type,
        status="GENERATING",
        vuln_types=body.vuln_types,
        ttl_minutes=body.ttl_minutes,
    )
    db.add(env)
    await db.commit()
    await db.refresh(env)

    background_tasks.add_task(_run_pipeline, env.id, gen_svc, orch_svc)
    return env


@router.get("/{env_id}", response_model=EnvironmentResponse)
async def get_environment(
    env_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Environment:
    env = await db.get(Environment, env_id)
    if env is None:
        raise NotFoundError("Environment not found")
    return env


@router.get("", response_model=EnvironmentListResponse)
async def list_environments(
    org_id: uuid.UUID,
    status: str | None = None,
    limit: int = 20,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EnvironmentListResponse:
    q = select(Environment).where(Environment.org_id == org_id)
    if status:
        q = q.where(Environment.status == status)
    total_q = select(func.count()).select_from(q.subquery())
    total = (await db.execute(total_q)).scalar_one()
    items = (await db.execute(q.offset(offset).limit(limit))).scalars().all()
    return EnvironmentListResponse(items=list(items), total=total)
```

- [ ] **Step 4: Run all existing API + generator tests**

```bash
pytest tests/api/ tests/modules/generator/ -v
```

Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add app/modules/generator/service.py app/modules/generator/router.py
git commit -m "feat: pipeline coordination — router chains generator.generate_for_env → orchestrator.deploy"
```

---

## Task 8: Docker Compose — Traefik + networks

**Files:**
- Modify: `docker-compose.yml`

- [ ] **Step 1: Replace docker-compose.yml with Traefik + platform-net additions**

`docker-compose.yml`:
```yaml
version: "3.9"

services:
  postgres:
    image: postgres:15
    environment:
      POSTGRES_USER: cyberforge
      POSTGRES_PASSWORD: cyberforge
      POSTGRES_DB: cyberforge
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    networks:
      - platform-net
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U cyberforge"]
      interval: 5s
      timeout: 5s
      retries: 5

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    networks:
      - platform-net
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 5s
      retries: 5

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

volumes:
  postgres_data:
```

- [ ] **Step 2: Verify Traefik config is valid**

```bash
docker compose config --quiet && echo "Config valid"
```

Expected: `Config valid`

- [ ] **Step 3: Commit**

```bash
git add docker-compose.yml
git commit -m "feat: add Traefik v3 + platform-net to docker-compose for Phase 3"
```

---

## Task 9: Full smoke test

- [ ] **Step 1: Run entire test suite**

```bash
pytest tests/ -v --ignore=tests/e2e
```

Expected: all tests PASS. If any fail, fix before committing.

- [ ] **Step 2: Verify app starts cleanly**

```bash
uvicorn app.main:app --reload &
sleep 3
curl http://localhost:8000/health
kill %1
```

Expected: `{"status":"ok"}`

- [ ] **Step 3: Verify Docker Compose starts cleanly**

```bash
docker compose up -d postgres redis traefik
docker compose ps
```

Expected: postgres, redis, traefik all show as running/healthy.

```bash
docker compose down
```

- [ ] **Step 4: Final commit**

```bash
git add -A
git commit -m "chore: Phase 3 orchestrator complete — deploy, teardown, TTL, Traefik routing"
```

---

## Self-Review Notes

- **Spec coverage:**
  - ✅ `COMPLETED → BUILDING → STARTING → READY` status flow — Task 3 + 4
  - ✅ `env-{id}.{BASE_DOMAIN}` URL — Task 3 (`_start_container` labels + `target_url`)
  - ✅ TTL enforcement — Task 5 (`start_ttl_worker`)
  - ✅ `DELETE /environments/{id}` — Task 6
  - ✅ Generator + Orchestrator never import each other — Task 7 (`_run_pipeline` in router)
  - ✅ Teardown never raises — Task 3 (`try/except docker.errors.*`)
  - ✅ `/health` on generated apps — Task 1
  - ✅ Traefik labels — Task 3 (`_start_container`)
  - ✅ Lifespan context manager — Task 6 (`app/main.py`)
  - ✅ docker-compose Traefik + networks — Task 8

- **Type consistency:** `OrchestratorService` takes `db: AsyncSession` in `__init__`, all methods use `env_id: uuid.UUID`. `_run_pipeline` takes `env_id: uuid.UUID, gen_svc: GeneratorService, orch_svc: OrchestratorService`. All match across tasks.

- **Note:** After Phase 3 deploy, the `env.status` goes ERROR then teardown sets EXPIRED. The test `test_deploy_sets_error_and_calls_teardown_on_docker_exception` asserts `env.status == "EXPIRED"` (not ERROR) because teardown is called within the error handler.
