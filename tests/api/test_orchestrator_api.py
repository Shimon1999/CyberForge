import uuid
from unittest.mock import AsyncMock, patch

import pytest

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

    with patch("docker.from_env"), patch(
        "app.modules.orchestrator.router.OrchestratorService.teardown",
        new_callable=AsyncMock,
    ) as mock_teardown:
        resp = await client.delete(f"/environments/{env.id}", headers=auth_headers)

    assert resp.status_code == 204
    mock_teardown.assert_awaited_once_with(env.id)


async def test_delete_environment_not_found_returns_404(client, auth_headers):
    fake_id = uuid.uuid4()
    with patch("docker.from_env"):
        resp = await client.delete(f"/environments/{fake_id}", headers=auth_headers)
    assert resp.status_code == 404
