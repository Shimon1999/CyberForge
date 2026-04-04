import uuid
import pytest
from sqlalchemy import text


@pytest.mark.asyncio
async def test_get_report_returns_200(client, auth_headers, db, test_user) -> None:
    org_id = uuid.uuid4()
    await db.execute(text(
        "INSERT INTO organizations (id, name, slug) VALUES (:id, :name, :slug)"
    ), {"id": str(org_id), "name": "Report Org", "slug": f"rorg-{org_id.hex[:8]}"})
    await db.execute(text(
        "INSERT INTO organization_members (user_id, org_id, role) VALUES (:u, :o, :r)"
    ), {"u": str(test_user.id), "o": str(org_id), "r": "owner"})
    env_id = uuid.uuid4()
    await db.execute(text(
        "INSERT INTO environments (id, org_id, created_by, app_type, status, vuln_types, ttl_minutes, target_url) "
        "VALUES (:id, :org_id, :user_id, :app_type, :status, cast(:vt as jsonb), :ttl, :url)"
    ), {
        "id": str(env_id), "org_id": str(org_id), "user_id": str(test_user.id),
        "app_type": "fintech", "status": "COMPLETED",
        "vt": '["BOLA"]', "ttl": 60, "url": "http://env-test.lvh.me",
    })
    run_id = uuid.uuid4()
    await db.execute(text(
        "INSERT INTO agent_runs (id, env_id, status, hints) "
        "VALUES (:id, :env_id, :status, cast(:hints as jsonb))"
    ), {"id": str(run_id), "env_id": str(env_id), "status": "COMPLETED", "hints": "[]"})
    report_id = uuid.uuid4()
    await db.execute(text(
        "INSERT INTO reports (id, env_id, run_id, coverage_pct, kill_chain, findings, missed_vulns) "
        "VALUES (:id, :env_id, :run_id, :cov, cast(:kc as jsonb), cast(:f as jsonb), cast(:mv as jsonb))"
    ), {
        "id": str(report_id), "env_id": str(env_id), "run_id": str(run_id),
        "cov": 100.0, "kc": "[]", "f": "[]", "mv": "[]",
    })
    await db.commit()

    resp = await client.get(f"/environments/{env_id}/report", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["coverage_pct"] == 100.0
    assert data["env_id"] == str(env_id)


@pytest.mark.asyncio
async def test_get_report_404_before_generation(client, auth_headers, db, test_user) -> None:
    org_id = uuid.uuid4()
    await db.execute(text(
        "INSERT INTO organizations (id, name, slug) VALUES (:id, :name, :slug)"
    ), {"id": str(org_id), "name": "Report Org2", "slug": f"rorg2-{org_id.hex[:8]}"})
    await db.execute(text(
        "INSERT INTO organization_members (user_id, org_id, role) VALUES (:u, :o, :r)"
    ), {"u": str(test_user.id), "o": str(org_id), "r": "owner"})
    env_id = uuid.uuid4()
    await db.execute(text(
        "INSERT INTO environments (id, org_id, created_by, app_type, status, vuln_types, ttl_minutes, target_url) "
        "VALUES (:id, :org_id, :user_id, :app_type, :status, cast(:vt as jsonb), :ttl, :url)"
    ), {
        "id": str(env_id), "org_id": str(org_id), "user_id": str(test_user.id),
        "app_type": "fintech", "status": "READY",
        "vt": '["BOLA"]', "ttl": 60, "url": "http://env-test2.lvh.me",
    })
    await db.commit()

    resp = await client.get(f"/environments/{env_id}/report", headers=auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_get_report_403_wrong_org(client, auth_headers, db, test_user) -> None:
    other_org_id = uuid.uuid4()
    await db.execute(text(
        "INSERT INTO organizations (id, name, slug) VALUES (:id, :name, :slug)"
    ), {"id": str(other_org_id), "name": "Other Org", "slug": f"oo-{other_org_id.hex[:8]}"})
    env_id = uuid.uuid4()
    await db.execute(text(
        "INSERT INTO environments (id, org_id, created_by, app_type, status, vuln_types, ttl_minutes, target_url) "
        "VALUES (:id, :org_id, :user_id, :app_type, :status, cast(:vt as jsonb), :ttl, :url)"
    ), {
        "id": str(env_id), "org_id": str(other_org_id), "user_id": str(test_user.id),
        "app_type": "fintech", "status": "COMPLETED",
        "vt": '["BOLA"]', "ttl": 60, "url": "http://env-other.lvh.me",
    })
    await db.commit()

    resp = await client.get(f"/environments/{env_id}/report", headers=auth_headers)
    assert resp.status_code == 403
