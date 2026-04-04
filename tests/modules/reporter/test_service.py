import uuid
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.report import Report


@pytest.mark.asyncio
async def test_report_model_persists(db: AsyncSession) -> None:
    """Verify Report model can be written and read back from DB."""
    from app.models.organization import Organization
    from app.models.environment import Environment
    from app.models.agent import AgentRun

    org = Organization(name="Reporter Org", slug=f"ro-{uuid.uuid4().hex[:8]}")
    db.add(org)
    await db.flush()

    env = Environment(
        org_id=org.id, app_type="fintech", status="COMPLETED",
        vuln_types=["BOLA"], ttl_minutes=60,
        target_url="http://test.example.com",
    )
    db.add(env)
    await db.flush()

    run = AgentRun(env_id=env.id, status="COMPLETED", hints=[])
    db.add(run)
    await db.flush()

    report = Report(
        env_id=env.id,
        run_id=run.id,
        coverage_pct=100.0,
        kill_chain=[],
        findings=[],
        missed_vulns=[],
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)

    assert report.id is not None
    assert report.coverage_pct == 100.0
