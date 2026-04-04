import uuid
from unittest.mock import MagicMock, patch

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
