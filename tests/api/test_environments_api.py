import uuid
import pytest
from sqlalchemy import text


@pytest.mark.asyncio
async def test_create_environment_returns_202(client, auth_headers, db, test_user):
    org_id = uuid.uuid4()
    await db.execute(text(
        "INSERT INTO organizations (id, name, slug) VALUES (:id, :name, :slug)"
    ), {"id": str(org_id), "name": "Test Org", "slug": f"org-{org_id.hex[:8]}"})
    await db.execute(text(
        "INSERT INTO organization_members (user_id, org_id, role) VALUES (:u, :o, :r)"
    ), {"u": str(test_user.id), "o": str(org_id), "r": "owner"})
    await db.commit()

    resp = await client.post("/environments", json={
        "app_type": "fintech",
        "vuln_types": ["BOLA"],
        "ttl_minutes": 60,
        "org_id": str(org_id),
    }, headers=auth_headers)

    assert resp.status_code == 202
    body = resp.json()
    assert "id" in body
    assert body["status"] == "GENERATING"


@pytest.mark.asyncio
async def test_create_environment_invalid_app_type(client, auth_headers):
    resp = await client.post("/environments", json={
        "app_type": "invalid_type",
        "vuln_types": ["BOLA"],
        "ttl_minutes": 60,
        "org_id": str(uuid.uuid4()),
    }, headers=auth_headers)
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_get_environment_not_found(client, auth_headers):
    resp = await client.get(f"/environments/{uuid.uuid4()}", headers=auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_list_environments(client, auth_headers, db, test_user):
    org_id = uuid.uuid4()
    await db.execute(text(
        "INSERT INTO organizations (id, name, slug) VALUES (:id, :name, :slug)"
    ), {"id": str(org_id), "name": "List Test Org", "slug": f"list-{org_id.hex[:8]}"})
    await db.commit()

    resp = await client.get(f"/environments?org_id={org_id}", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert "items" in body
    assert "total" in body
    assert body["total"] == 0
