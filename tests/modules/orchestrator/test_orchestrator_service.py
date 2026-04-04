import uuid
from unittest.mock import MagicMock, patch

import docker
import pytest
from sqlalchemy import text

from app.config import settings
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

    # teardown now also cleans up the traffic simulator container
    mock_client.containers.get.assert_any_call(f"env-{env_id}-app")
    mock_client.containers.get.assert_any_call(f"env-{env_id}-traffic")
    assert mock_client.containers.get.call_count == 2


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
    import zipfile as zf_mod
    bundle = tmp_path / "bundle.zip"
    with zf_mod.ZipFile(bundle, "w") as zf:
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

    import zipfile as zf_mod
    bundle = tmp_path / "bundle.zip"
    with zf_mod.ZipFile(bundle, "w") as zf:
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

    import zipfile as zf_mod
    bundle = tmp_path / "bundle.zip"
    with zf_mod.ZipFile(bundle, "w") as zf:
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
