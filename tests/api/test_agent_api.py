import uuid
import pytest
from sqlalchemy import text


@pytest.mark.asyncio
async def test_start_attack_returns_202(client, auth_headers, db, test_user):
    org_id = uuid.uuid4()
    await db.execute(text(
        "INSERT INTO organizations (id, name, slug) VALUES (:id, :name, :slug)"
    ), {"id": str(org_id), "name": "Agent Org", "slug": f"ao-{org_id.hex[:8]}"})
    await db.execute(text(
        "INSERT INTO organization_members (user_id, org_id, role) VALUES (:u, :o, :r)"
    ), {"u": str(test_user.id), "o": str(org_id), "r": "owner"})
    env_id = uuid.uuid4()
    await db.execute(text(
        "INSERT INTO environments (id, org_id, created_by, app_type, status, vuln_types, ttl_minutes, target_url) "
        "VALUES (:id, :org_id, :user_id, :app_type, :status, cast(:vuln_types as jsonb), :ttl, :url)"
    ), {
        "id": str(env_id), "org_id": str(org_id), "user_id": str(test_user.id),
        "app_type": "fintech", "status": "READY",
        "vuln_types": '["BOLA"]', "ttl": 60,
        "url": "http://env-test.lvh.me",
    })
    await db.commit()

    resp = await client.post(
        f"/environments/{env_id}/attack",
        json={"hints": []},
        headers=auth_headers,
    )
    assert resp.status_code == 202
    data = resp.json()
    assert data["status"] == "PENDING"
    assert data["env_id"] == str(env_id)


@pytest.mark.asyncio
async def test_add_hint_returns_updated_run(client, auth_headers, db, test_user):
    org_id = uuid.uuid4()
    await db.execute(text(
        "INSERT INTO organizations (id, name, slug) VALUES (:id, :name, :slug)"
    ), {"id": str(org_id), "name": "Agent Org2", "slug": f"ao2-{org_id.hex[:8]}"})
    await db.execute(text(
        "INSERT INTO organization_members (user_id, org_id, role) VALUES (:u, :o, :r)"
    ), {"u": str(test_user.id), "o": str(org_id), "r": "owner"})
    env_id = uuid.uuid4()
    await db.execute(text(
        "INSERT INTO environments (id, org_id, created_by, app_type, status, vuln_types, ttl_minutes, target_url) "
        "VALUES (:id, :org_id, :user_id, :app_type, :status, cast(:vuln_types as jsonb), :ttl, :url)"
    ), {
        "id": str(env_id), "org_id": str(org_id), "user_id": str(test_user.id),
        "app_type": "fintech", "status": "READY",
        "vuln_types": '["BOLA"]', "ttl": 60,
        "url": "http://env-test2.lvh.me",
    })
    await db.commit()

    await client.post(f"/environments/{env_id}/attack", json={"hints": []}, headers=auth_headers)

    resp = await client.post(
        f"/environments/{env_id}/attack/hints",
        json={"hint": "try the admin endpoints"},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "try the admin endpoints" in data["hints"]
