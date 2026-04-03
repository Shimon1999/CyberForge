import uuid
import pytest
from sqlalchemy import select
from app.models.environment import Environment, VulnerabilityManifest
from app.models.organization import Organization
from app.modules.generator.manifest_writer import ManifestWriter
from app.modules.generator.vuln_injector import InjectionResult


async def _make_env(db) -> uuid.UUID:
    org = Organization(name="Test Org", slug=f"test-{uuid.uuid4().hex[:8]}")
    db.add(org)
    await db.flush()
    env = Environment(
        org_id=org.id,
        app_type="fintech",
        vuln_types=["BOLA"],
        ttl_minutes=30,
    )
    db.add(env)
    await db.flush()
    return env.id


@pytest.mark.asyncio
async def test_writes_manifest_rows(db):
    env_id = await _make_env(db)
    results = [
        InjectionResult(
            vuln_type="BOLA",
            file_path="routes.py",
            line_number=42,
            code_snippet="    # VULNERABLE: no ownership check\n",
        ),
        InjectionResult(
            vuln_type="BROKEN_AUTH",
            file_path="routes.py",
            line_number=87,
            code_snippet='    token = jwt.encode({"sub": user["id"]}, "secret")\n',
        ),
    ]
    meta = {
        "app_type": "fintech",
        "entities": {"primary": "Account"},
        "domain_description": "banking API",
    }

    writer = ManifestWriter(db)
    await writer.write(env_id=env_id, injection_results=results, meta=meta)
    await db.commit()

    rows = (await db.execute(
        select(VulnerabilityManifest).where(VulnerabilityManifest.env_id == env_id)
    )).scalars().all()

    assert len(rows) == 2
    vuln_types = {r.vuln_type for r in rows}
    assert "BOLA" in vuln_types
    assert "BROKEN_AUTH" in vuln_types
    assert rows[0].env_id == env_id
    assert rows[0].line_number > 0


@pytest.mark.asyncio
async def test_empty_results_writes_nothing(db):
    env_id = await _make_env(db)
    writer = ManifestWriter(db)
    await writer.write(env_id=env_id, injection_results=[], meta={})
    await db.commit()

    rows = (await db.execute(
        select(VulnerabilityManifest).where(VulnerabilityManifest.env_id == env_id)
    )).scalars().all()
    assert len(rows) == 0
