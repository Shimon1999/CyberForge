import uuid
import pytest
from unittest.mock import AsyncMock, patch
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Organization
from app.models.environment import Environment, VulnerabilityManifest
from app.models.agent import AgentRun, AgentFinding
from app.models.report import Report


# ── helpers ──────────────────────────────────────────────────────────────────

async def _make_env(db: AsyncSession) -> tuple[Organization, Environment]:
    org = Organization(name=f"Org-{uuid.uuid4().hex[:6]}", slug=f"o-{uuid.uuid4().hex[:8]}")
    db.add(org)
    await db.flush()
    env = Environment(
        org_id=org.id, app_type="fintech", status="COMPLETED",
        vuln_types=["BOLA"], ttl_minutes=60,
        target_url="http://test.example.com",
    )
    db.add(env)
    await db.flush()
    return org, env


async def _make_manifest(db: AsyncSession, env_id: uuid.UUID, vuln_type: str) -> VulnerabilityManifest:
    m = VulnerabilityManifest(
        env_id=env_id,
        vuln_type=vuln_type,
        file_path="app/routes.py",
        line_number=42,
        code_snippet="return db.get(Account, id)",
        description="No ownership check",
        remediation_hint="Check ownership before returning",
        owasp_id="API1:2023",
        name="Broken Object Level Authorization",
        severity="HIGH",
    )
    db.add(m)
    await db.flush()
    return m


async def _make_run(db: AsyncSession, env_id: uuid.UUID) -> AgentRun:
    run = AgentRun(env_id=env_id, status="COMPLETED", hints=[])
    db.add(run)
    await db.flush()
    return run


async def _make_finding(
    db: AsyncSession,
    run_id: uuid.UUID,
    env_id: uuid.UUID,
    vuln_type: str,
    confidence: float,
) -> AgentFinding:
    f = AgentFinding(
        run_id=run_id,
        env_id=env_id,
        vuln_type=vuln_type,
        confidence=confidence,
        evidence="Got 200 with another user's data",
        request_log={"method": "GET", "url": "/accounts/2", "status_code": 200, "response_body": "..."},
    )
    db.add(f)
    await db.flush()
    return f


# ── model smoke test ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_report_model_persists(db: AsyncSession) -> None:
    from app.models.report import Report
    _, env = await _make_env(db)
    run = await _make_run(db, env.id)
    report = Report(
        env_id=env.id, run_id=run.id,
        coverage_pct=100.0, kill_chain=[], findings=[], missed_vulns=[],
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)
    assert report.id is not None
    assert report.coverage_pct == 100.0


# ── service tests ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_generate_confirmed_finding(db: AsyncSession) -> None:
    from app.modules.reporter.service import ReporterService
    _, env = await _make_env(db)
    await _make_manifest(db, env.id, "BOLA")
    run = await _make_run(db, env.id)
    await _make_finding(db, run.id, env.id, "BOLA", confidence=0.95)
    await db.commit()

    with patch(
        "app.modules.reporter.service.generate_remediation_diff",
        new_callable=AsyncMock,
    ) as mock_diff:
        mock_diff.return_value = "- old\n+ new"
        report = await ReporterService(db).generate(env.id, run.id)

    assert report.coverage_pct == 100.0
    assert len(report.findings) == 1
    assert report.findings[0]["status"] == "CONFIRMED"
    assert report.findings[0]["vuln_type"] == "BOLA"
    assert len(report.kill_chain) == 1
    assert len(report.missed_vulns) == 0
    assert report.findings[0]["remediation_diff"] == "- old\n+ new"


@pytest.mark.asyncio
async def test_generate_partial_finding(db: AsyncSession) -> None:
    from app.modules.reporter.service import ReporterService
    _, env = await _make_env(db)
    await _make_manifest(db, env.id, "BOLA")
    run = await _make_run(db, env.id)
    await _make_finding(db, run.id, env.id, "BOLA", confidence=0.5)
    await db.commit()

    with patch(
        "app.modules.reporter.service.generate_remediation_diff",
        new_callable=AsyncMock,
        return_value="- old\n+ new",
    ):
        report = await ReporterService(db).generate(env.id, run.id)

    assert report.findings[0]["status"] == "PARTIAL"
    # PARTIAL findings do NOT appear in kill_chain
    assert len(report.kill_chain) == 0
    # Coverage still counts PARTIAL
    assert report.coverage_pct == 100.0


@pytest.mark.asyncio
async def test_generate_missed_vuln(db: AsyncSession) -> None:
    from app.modules.reporter.service import ReporterService
    _, env = await _make_env(db)
    await _make_manifest(db, env.id, "BOLA")
    await _make_manifest(db, env.id, "SSRF")
    run = await _make_run(db, env.id)
    # Agent only found BOLA
    await _make_finding(db, run.id, env.id, "BOLA", confidence=0.9)
    await db.commit()

    with patch(
        "app.modules.reporter.service.generate_remediation_diff",
        new_callable=AsyncMock,
        return_value="diff",
    ):
        report = await ReporterService(db).generate(env.id, run.id)

    assert report.coverage_pct == 50.0
    assert len(report.missed_vulns) == 1
    assert report.missed_vulns[0]["vuln_type"] == "SSRF"


@pytest.mark.asyncio
async def test_generate_idempotent(db: AsyncSession) -> None:
    from app.modules.reporter.service import ReporterService
    _, env = await _make_env(db)
    await _make_manifest(db, env.id, "BOLA")
    run = await _make_run(db, env.id)
    await _make_finding(db, run.id, env.id, "BOLA", confidence=0.9)
    await db.commit()

    with patch(
        "app.modules.reporter.service.generate_remediation_diff",
        new_callable=AsyncMock,
        return_value="diff",
    ):
        svc = ReporterService(db)
        report1 = await svc.generate(env.id, run.id)
        report2 = await svc.generate(env.id, run.id)

    assert report1.id == report2.id


@pytest.mark.asyncio
async def test_llm_fallback_on_error(db: AsyncSession) -> None:
    from app.modules.reporter.service import ReporterService
    _, env = await _make_env(db)
    await _make_manifest(db, env.id, "BOLA")
    run = await _make_run(db, env.id)
    await _make_finding(db, run.id, env.id, "BOLA", confidence=0.9)
    await db.commit()

    with patch(
        "app.modules.reporter.service.generate_remediation_diff",
        new_callable=AsyncMock,
        side_effect=RuntimeError("LLM error"),
    ):
        report = await ReporterService(db).generate(env.id, run.id)

    # Falls back to remediation_hint from manifest
    assert report.findings[0]["remediation_diff"] == "Check ownership before returning"


@pytest.mark.asyncio
async def test_reporter_triggered_after_run_completes(db: AsyncSession) -> None:
    """Verify ReporterService.generate is called after run_attack_background completes."""
    from unittest.mock import patch
    from app.modules.agent.service import AgentService

    _, env = await _make_env(db)
    run = await _make_run(db, env.id)
    await db.commit()

    with (
        patch("app.modules.agent.service.AgentRunner") as mock_runner_cls,
        patch("app.modules.agent.service.ReporterService") as mock_reporter_cls,
    ):
        mock_runner_cls.return_value.run = AsyncMock()
        mock_reporter_inst = AsyncMock()
        mock_reporter_inst.generate = AsyncMock()
        mock_reporter_cls.return_value = mock_reporter_inst

        svc = AgentService(db)
        await svc.run_attack_background(
            run_id=run.id,
            env_id=env.id,
            target_url="http://test.example.com",
            app_type="fintech",
            hints=[],
        )

    mock_reporter_inst.generate.assert_called_once_with(env.id, run.id)
