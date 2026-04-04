# Phase 5: Reporter Module Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Reporter module that cross-references agent findings against the ground truth manifest, generates LLM remediation diffs for confirmed exploits, persists a structured report, and exposes a Report View frontend page.

**Architecture:** `ReporterService.generate()` is called automatically at the end of `run_attack_background()` in the agent service after the attack run completes. The service is the only place in the codebase that reads `vulnerability_manifest`. It produces a `Report` ORM row with findings (CONFIRMED/PARTIAL), missed vulns, coverage percentage, and LLM-generated remediation diffs stored as JSONB. A dedicated `GET /environments/{id}/report` endpoint serves the data to a new React `ReportPage`.

**Tech Stack:** Python 3.11 · FastAPI · SQLAlchemy 2.x asyncpg · Pydantic v2 · Anthropic Claude API (via `LLMProvider`) · React 18 · TypeScript

---

## File Map

**Create:**
- `app/models/report.py` — `Report` ORM model
- `app/modules/reporter/__init__.py` — empty package marker
- `app/modules/reporter/llm.py` — `generate_remediation_diff()` async function
- `app/modules/reporter/service.py` — `ReporterService.generate()` orchestration
- `app/modules/reporter/schemas.py` — Pydantic response models
- `app/modules/reporter/router.py` — `GET /environments/{id}/report`
- `migrations/versions/<hash>_add_reports_table.py` — DB migration
- `tests/modules/reporter/__init__.py` — empty
- `tests/modules/reporter/test_llm.py` — LLM unit tests
- `tests/modules/reporter/test_service.py` — service unit tests
- `tests/api/test_report_api.py` — API integration tests
- `frontend/src/api/report.ts` — TypeScript API client + types
- `frontend/src/pages/ReportPage.tsx` — Report View page

**Modify:**
- `app/models/__init__.py` — add `Report` import
- `app/main.py` — import `Report` model for metadata registration + include reporter router
- `app/modules/agent/service.py` — add `ReporterService.generate()` call after run completes
- `frontend/src/App.tsx` — add `/environments/:id/report` route
- `frontend/src/pages/AttackConsolePage.tsx` — add "VIEW REPORT →" button on complete

---

## Task 1: Report ORM Model

**Files:**
- Create: `app/models/report.py`
- Modify: `app/models/__init__.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/modules/reporter/test_service.py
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
```

Also create the test package marker:
```
# tests/modules/reporter/__init__.py
(empty file)
```

- [ ] **Step 2: Run test to verify it fails**

```bash
.venv/bin/python -m pytest tests/modules/reporter/test_service.py::test_report_model_persists -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'app.models.report'`

- [ ] **Step 3: Create `app/models/report.py`**

```python
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    env_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("environments.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    coverage_pct: Mapped[float] = mapped_column(Float, nullable=False)
    kill_chain: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    findings: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    missed_vulns: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False,
    )
```

- [ ] **Step 4: Register `Report` in `app/models/__init__.py`**

```python
from app.models.agent import AgentFinding, AgentRun, AgentStep
from app.models.environment import Environment, VulnerabilityManifest
from app.models.organization import APIToken, Organization, OrganizationMember
from app.models.report import Report
from app.models.user import User

__all__ = [
    "User",
    "Organization",
    "OrganizationMember",
    "APIToken",
    "Environment",
    "VulnerabilityManifest",
    "AgentRun",
    "AgentStep",
    "AgentFinding",
    "Report",
]
```

- [ ] **Step 5: Run test to verify it passes**

```bash
.venv/bin/python -m pytest tests/modules/reporter/test_service.py::test_report_model_persists -v
```

Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add app/models/report.py app/models/__init__.py tests/modules/reporter/__init__.py tests/modules/reporter/test_service.py
git commit -m "feat: add Report ORM model"
```

---

## Task 2: Alembic Migration

**Files:**
- Create: `migrations/versions/<hash>_add_reports_table.py`

- [ ] **Step 1: Generate migration**

```bash
alembic revision --autogenerate -m "add_reports_table"
```

Expected output: `Generating .../migrations/versions/<hash>_add_reports_table.py ... done`

- [ ] **Step 2: Verify migration content**

Open the generated file and confirm the `upgrade()` function contains:

```python
def upgrade() -> None:
    op.create_table('reports',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('env_id', sa.UUID(), nullable=False),
        sa.Column('run_id', sa.UUID(), nullable=False),
        sa.Column('coverage_pct', sa.Float(), nullable=False),
        sa.Column('kill_chain', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('findings', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('missed_vulns', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('generated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['env_id'], ['environments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['run_id'], ['agent_runs.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_reports_env_id'), 'reports', ['env_id'], unique=False)
```

If the content differs significantly, replace the upgrade/downgrade bodies with the above (plus a matching `drop_index` / `drop_table` in `downgrade()`).

- [ ] **Step 3: Apply migration**

```bash
alembic upgrade head
```

Expected: `Running upgrade <prev> -> <hash>, add_reports_table`

- [ ] **Step 4: Commit**

```bash
git add migrations/versions/
git commit -m "feat: add reports table migration"
```

---

## Task 3: LLM Remediation Diff Generator

**Files:**
- Create: `app/modules/reporter/__init__.py`
- Create: `app/modules/reporter/llm.py`
- Create: `tests/modules/reporter/test_llm.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/modules/reporter/test_llm.py
import pytest
from unittest.mock import AsyncMock

from app.shared.llm import set_llm_provider
from app.modules.reporter.llm import generate_remediation_diff


class _MockLLM:
    def __init__(self, response: str) -> None:
        self._response = response
        self.complete = AsyncMock(return_value=response)


@pytest.mark.asyncio
async def test_generate_remediation_diff_returns_string() -> None:
    mock = _MockLLM("- return db.get(Account, id)\n+ if account.owner_id != user.id: raise 403")
    set_llm_provider(mock)

    result = await generate_remediation_diff(
        code_snippet="return db.get(Account, id)",
        vuln_type="BOLA",
        remediation_hint="Check ownership before returning",
    )

    assert isinstance(result, str)
    assert len(result) > 0
    mock.complete.assert_called_once()


@pytest.mark.asyncio
async def test_strips_markdown_fences() -> None:
    raw = "```diff\n- old line\n+ new line\n```"
    mock = _MockLLM(raw)
    set_llm_provider(mock)

    result = await generate_remediation_diff(
        code_snippet="old line",
        vuln_type="BOLA",
        remediation_hint="fix it",
    )

    assert result == "- old line\n+ new line"
    assert "```" not in result
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
.venv/bin/python -m pytest tests/modules/reporter/test_llm.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'app.modules.reporter'`

- [ ] **Step 3: Create `app/modules/reporter/__init__.py`**

```python
# empty
```

- [ ] **Step 4: Create `app/modules/reporter/llm.py`**

```python
import logging

from app.shared.llm import get_llm_provider

logger = logging.getLogger(__name__)

_REMEDIATION_PROMPT = """\
You are a security engineer writing remediation guidance.

Vulnerable code ({vuln_type}):
```
{code_snippet}
```

Hint: {remediation_hint}

Write a concise unified diff (before/after) showing exactly how to fix this vulnerability.
Use - for lines to remove and + for lines to add.
Show only the changed lines plus 2 lines of context above and below.
Return ONLY the diff, no explanation, no markdown fences.
"""


async def generate_remediation_diff(
    code_snippet: str,
    vuln_type: str,
    remediation_hint: str,
) -> str:
    llm = get_llm_provider()
    raw = await llm.complete(
        _REMEDIATION_PROMPT.format(
            vuln_type=vuln_type,
            code_snippet=code_snippet,
            remediation_hint=remediation_hint,
        )
    )
    return raw.strip().removeprefix("```diff").removeprefix("```").removesuffix("```").strip()
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
.venv/bin/python -m pytest tests/modules/reporter/test_llm.py -v
```

Expected: PASS (2 tests)

- [ ] **Step 6: Commit**

```bash
git add app/modules/reporter/__init__.py app/modules/reporter/llm.py tests/modules/reporter/test_llm.py
git commit -m "feat: add generate_remediation_diff LLM function"
```

---

## Task 4: ReporterService

**Files:**
- Create: `app/modules/reporter/service.py`
- Modify: `tests/modules/reporter/test_service.py` (add 4 new tests)

- [ ] **Step 1: Write failing tests** (append to `tests/modules/reporter/test_service.py`)

```python
import uuid
import pytest
from unittest.mock import AsyncMock, patch
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Organization
from app.models.environment import Environment, VulnerabilityManifest
from app.models.agent import AgentRun, AgentFinding
from app.models.report import Report
from app.modules.reporter.service import ReporterService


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


# ── tests ─────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_generate_confirmed_finding(db: AsyncSession) -> None:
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
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
.venv/bin/python -m pytest tests/modules/reporter/test_service.py -v -k "not test_report_model_persists"
```

Expected: FAIL with `ModuleNotFoundError: No module named 'app.modules.reporter.service'`

- [ ] **Step 3: Create `app/modules/reporter/service.py`**

```python
import logging
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import AgentFinding
from app.models.environment import VulnerabilityManifest
from app.models.report import Report
from app.modules.reporter.llm import generate_remediation_diff

logger = logging.getLogger(__name__)


class ReporterService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def generate(self, env_id: uuid.UUID, run_id: uuid.UUID) -> Report:
        # Idempotency — return existing report if already generated
        existing = (
            await self._db.execute(select(Report).where(Report.env_id == env_id))
        ).scalar_one_or_none()
        if existing is not None:
            return existing

        # Load manifest (ground truth — only place in codebase that reads this table)
        manifest_rows = list(
            (
                await self._db.execute(
                    select(VulnerabilityManifest).where(VulnerabilityManifest.env_id == env_id)
                )
            ).scalars().all()
        )

        # Load agent findings ordered by discovery time
        findings_rows = list(
            (
                await self._db.execute(
                    select(AgentFinding)
                    .where(AgentFinding.run_id == run_id)
                    .order_by(AgentFinding.discovered_at.asc())
                )
            ).scalars().all()
        )

        # Index manifest by vuln_type for O(1) lookup
        manifest_by_type = {m.vuln_type: m for m in manifest_rows}
        matched_types: set[str] = set()
        report_findings: list[dict] = []

        for finding in findings_rows:
            manifest_entry = manifest_by_type.get(finding.vuln_type)
            status = "CONFIRMED" if finding.confidence >= 0.7 else "PARTIAL"
            matched_types.add(finding.vuln_type)

            # LLM remediation diff — fall back to remediation_hint on any error
            remediation_diff = manifest_entry.remediation_hint if manifest_entry else ""
            if manifest_entry:
                try:
                    remediation_diff = await generate_remediation_diff(
                        code_snippet=manifest_entry.code_snippet,
                        vuln_type=finding.vuln_type,
                        remediation_hint=manifest_entry.remediation_hint,
                    )
                except Exception as exc:
                    logger.warning(
                        "[reporter] LLM diff failed for %s, using hint: %s",
                        finding.vuln_type,
                        exc,
                    )

            report_findings.append({
                "vuln_type": finding.vuln_type,
                "owasp_id": manifest_entry.owasp_id if manifest_entry else None,
                "name": manifest_entry.name if manifest_entry else None,
                "severity": manifest_entry.severity if manifest_entry else None,
                "confidence": finding.confidence,
                "status": status,
                "evidence": finding.evidence,
                "request_log": finding.request_log,
                "code_snippet": manifest_entry.code_snippet if manifest_entry else "",
                "file_path": manifest_entry.file_path if manifest_entry else "",
                "line_number": manifest_entry.line_number if manifest_entry else 0,
                "remediation_diff": remediation_diff,
            })

        # Missed = manifest entries with no matching agent finding
        missed_vulns = [
            {
                "vuln_type": m.vuln_type,
                "owasp_id": m.owasp_id,
                "name": m.name,
                "severity": m.severity,
                "description": m.description,
                "endpoint": m.endpoint,
                "method": m.method,
            }
            for m in manifest_rows
            if m.vuln_type not in matched_types
        ]

        # Coverage = (confirmed + partial) / total injected * 100
        total_injected = len(manifest_rows)
        found_count = len(report_findings)
        coverage_pct = round(found_count / total_injected * 100, 1) if total_injected > 0 else 0.0

        # Kill chain = CONFIRMED findings only, already in discovered_at order
        kill_chain = [f for f in report_findings if f["status"] == "CONFIRMED"]

        report = Report(
            env_id=env_id,
            run_id=run_id,
            coverage_pct=coverage_pct,
            kill_chain=kill_chain,
            findings=report_findings,
            missed_vulns=missed_vulns,
        )
        self._db.add(report)
        await self._db.commit()
        await self._db.refresh(report)
        return report
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
.venv/bin/python -m pytest tests/modules/reporter/test_service.py -v
```

Expected: PASS (6 tests — the model test from Task 1 + 5 new service tests)

- [ ] **Step 5: Commit**

```bash
git add app/modules/reporter/service.py tests/modules/reporter/test_service.py
git commit -m "feat: add ReporterService with cross-reference and LLM remediation diffs"
```

---

## Task 5: Reporter Schemas, Router, and API Registration

**Files:**
- Create: `app/modules/reporter/schemas.py`
- Create: `app/modules/reporter/router.py`
- Modify: `app/main.py`
- Create: `tests/api/test_report_api.py`

- [ ] **Step 1: Write failing API tests**

```python
# tests/api/test_report_api.py
import uuid
import pytest
from sqlalchemy import text
from unittest.mock import AsyncMock, patch


@pytest.mark.asyncio
async def test_get_report_returns_200(client, auth_headers, db, test_user) -> None:
    # Set up org, env, manifest, run, finding, report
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
    # Env belongs to a different org that test_user is NOT a member of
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
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
.venv/bin/python -m pytest tests/api/test_report_api.py -v
```

Expected: FAIL (404/403 tests will fail because the route doesn't exist yet — they'll get 404 from FastAPI's routing, not our domain 404)

- [ ] **Step 3: Create `app/modules/reporter/schemas.py`**

```python
from pydantic import BaseModel


class ReportFindingResponse(BaseModel):
    vuln_type: str
    owasp_id: str | None
    name: str | None
    severity: str | None
    confidence: float
    status: str
    evidence: str
    request_log: dict
    code_snippet: str
    file_path: str
    line_number: int
    remediation_diff: str


class MissedVulnResponse(BaseModel):
    vuln_type: str
    owasp_id: str | None
    name: str | None
    severity: str | None
    description: str
    endpoint: str | None
    method: str | None


class ReportResponse(BaseModel):
    id: str
    env_id: str
    run_id: str
    coverage_pct: float
    kill_chain: list[ReportFindingResponse]
    findings: list[ReportFindingResponse]
    missed_vulns: list[MissedVulnResponse]
    generated_at: str
```

- [ ] **Step 4: Create `app/modules/reporter/router.py`**

```python
import uuid

from fastapi import Depends
from fastapi.routing import APIRouter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.environment import Environment
from app.models.organization import OrganizationMember
from app.models.report import Report
from app.models.user import User
from app.modules.reporter.schemas import (
    MissedVulnResponse,
    ReportFindingResponse,
    ReportResponse,
)
from app.shared.deps import get_current_user
from app.shared.exceptions import ForbiddenError, NotFoundError

router = APIRouter(prefix="/environments", tags=["reporter"])


@router.get("/{env_id}/report", response_model=ReportResponse)
async def get_report(
    env_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReportResponse:
    env = await db.get(Environment, env_id)
    if env is None:
        raise NotFoundError("Environment not found")

    # Verify caller belongs to the env's org
    membership = (
        await db.execute(
            select(OrganizationMember).where(
                OrganizationMember.org_id == env.org_id,
                OrganizationMember.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if membership is None:
        raise ForbiddenError("Access denied")

    report = (
        await db.execute(select(Report).where(Report.env_id == env_id))
    ).scalar_one_or_none()
    if report is None:
        raise NotFoundError("Report not yet generated")

    return ReportResponse(
        id=str(report.id),
        env_id=str(report.env_id),
        run_id=str(report.run_id),
        coverage_pct=report.coverage_pct,
        kill_chain=[ReportFindingResponse(**f) for f in report.kill_chain],
        findings=[ReportFindingResponse(**f) for f in report.findings],
        missed_vulns=[MissedVulnResponse(**v) for v in report.missed_vulns],
        generated_at=report.generated_at.isoformat(),
    )
```

- [ ] **Step 5: Register reporter model + router in `app/main.py`**

```python
import logging
from contextlib import asynccontextmanager

logging.basicConfig(level=logging.INFO)

from fastapi import FastAPI

from app.modules.agent.router import router as agent_router
from app.modules.auth.router import orgs_router, router as auth_router
from app.modules.generator.router import router as generator_router
from app.modules.orchestrator.router import router as orchestrator_router
from app.modules.orchestrator.worker import start_ttl_worker
from app.modules.reporter.router import router as reporter_router
from app.shared.exceptions import AppError, app_error_handler

import app.models.agent   # noqa: F401 — registers ORM models with Base.metadata
import app.models.report  # noqa: F401 — registers Report model with Base.metadata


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
    app.include_router(agent_router)
    app.include_router(reporter_router)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app


app = create_app()
```

- [ ] **Step 6: Run tests to verify they pass**

```bash
.venv/bin/python -m pytest tests/api/test_report_api.py -v
```

Expected: PASS (3 tests)

- [ ] **Step 7: Commit**

```bash
git add app/modules/reporter/schemas.py app/modules/reporter/router.py app/main.py tests/api/test_report_api.py
git commit -m "feat: add reporter schemas, router, and register in main.py"
```

---

## Task 6: Auto-Trigger Reporter from Agent Service

**Files:**
- Modify: `app/modules/agent/service.py`

- [ ] **Step 1: Write failing test** (append to `tests/modules/reporter/test_service.py`)

```python
@pytest.mark.asyncio
async def test_reporter_triggered_after_run_completes(db: AsyncSession) -> None:
    """Verify ReporterService.generate is called after run_attack_background completes."""
    from app.modules.agent.service import AgentService
    from app.models.environment import Environment
    from app.models.organization import Organization
    from app.models.agent import AgentRun

    org = Organization(name=f"Trigger-{uuid.uuid4().hex[:6]}", slug=f"tr-{uuid.uuid4().hex[:8]}")
    db.add(org)
    await db.flush()
    env = Environment(
        org_id=org.id, app_type="fintech", status="READY",
        vuln_types=["BOLA"], ttl_minutes=60,
        target_url="http://test.example.com",
    )
    db.add(env)
    await db.flush()
    run = AgentRun(env_id=env.id, status="PENDING", hints=[])
    db.add(run)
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
```

- [ ] **Step 2: Run test to verify it fails**

```bash
.venv/bin/python -m pytest tests/modules/reporter/test_service.py::test_reporter_triggered_after_run_completes -v
```

Expected: FAIL — `AssertionError: Expected 'generate' to have been called once. Called 0 times.`

- [ ] **Step 3: Modify `app/modules/agent/service.py`**

Add the import and the call. Replace the `run_attack_background` method:

```python
import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import AgentFinding, AgentRun
from app.models.environment import Environment
from app.modules.agent.runner import AgentRunner
from app.modules.reporter.service import ReporterService
from app.shared.exceptions import NotFoundError

logger = logging.getLogger(__name__)


class AgentService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def start_attack(self, env_id: uuid.UUID, hints: list[str]) -> AgentRun:
        env = await self._db.get(Environment, env_id)
        if env is None:
            raise NotFoundError("Environment not found")
        if env.status not in ("READY", "COMPLETED"):
            raise ValueError(f"Environment must be READY to attack. Current status: {env.status}")
        if env.target_url is None:
            raise ValueError("Environment has no target URL")

        run = AgentRun(env_id=env_id, status="PENDING", hints=hints, started_at=datetime.now(timezone.utc))
        self._db.add(run)
        await self._db.commit()
        await self._db.refresh(run)
        return run

    async def get_status(self, env_id: uuid.UUID) -> tuple[AgentRun, list[AgentFinding]]:
        result = await self._db.execute(
            select(AgentRun).where(AgentRun.env_id == env_id).order_by(AgentRun.created_at.desc()).limit(1)
        )
        run = result.scalar_one_or_none()
        if run is None:
            raise NotFoundError("No attack run found for this environment")

        findings_result = await self._db.execute(
            select(AgentFinding).where(AgentFinding.run_id == run.id)
        )
        findings = list(findings_result.scalars().all())
        return run, findings

    async def add_hint(self, env_id: uuid.UUID, hint: str) -> AgentRun:
        result = await self._db.execute(
            select(AgentRun).where(AgentRun.env_id == env_id).order_by(AgentRun.created_at.desc()).limit(1)
        )
        run = result.scalar_one_or_none()
        if run is None:
            raise NotFoundError("No active attack run for this environment")

        run.hints = list(run.hints) + [hint]
        await self._db.commit()
        await self._db.refresh(run)
        return run

    async def stop_attack(self, env_id: uuid.UUID) -> None:
        result = await self._db.execute(
            select(AgentRun).where(AgentRun.env_id == env_id, AgentRun.status == "RUNNING")
        )
        run = result.scalar_one_or_none()
        if run:
            run.status = "STOPPED"
            run.completed_at = datetime.now(timezone.utc)
            await self._db.commit()

        env = await self._db.get(Environment, env_id)
        if env and env.status == "ATTACKING":
            env.status = "COMPLETED"
            await self._db.commit()

    async def run_attack_background(
        self, run_id: uuid.UUID, env_id: uuid.UUID, target_url: str, app_type: str, hints: list[str]
    ) -> None:
        """Called as a background task. Runs agent, then triggers reporter."""
        run = await self._db.get(AgentRun, run_id)
        if run is None:
            return

        run.status = "RUNNING"
        await self._db.commit()

        try:
            runner = AgentRunner(db=self._db, run_id=run_id, env_id=env_id)
            await runner.run(target_url=target_url, app_type=app_type, hints=hints)

            run.status = "COMPLETED"
            run.completed_at = datetime.now(timezone.utc)
            await self._db.commit()

            await ReporterService(self._db).generate(env_id, run_id)

        except Exception as exc:
            logger.exception("[agent_service] %s — run failed: %s", run_id, exc)
            run.status = "ERROR"
            await self._db.commit()
```

- [ ] **Step 4: Run test to verify it passes**

```bash
.venv/bin/python -m pytest tests/modules/reporter/test_service.py::test_reporter_triggered_after_run_completes -v
```

Expected: PASS

- [ ] **Step 5: Run full reporter test suite**

```bash
.venv/bin/python -m pytest tests/modules/reporter/ tests/api/test_report_api.py -v
```

Expected: PASS (all tests)

- [ ] **Step 6: Commit**

```bash
git add app/modules/agent/service.py tests/modules/reporter/test_service.py
git commit -m "feat: auto-trigger ReporterService after agent run completes"
```

---

## Task 7: Frontend — Report API Client + Report Page

**Files:**
- Create: `frontend/src/api/report.ts`
- Create: `frontend/src/pages/ReportPage.tsx`
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/pages/AttackConsolePage.tsx`

- [ ] **Step 1: Create `frontend/src/api/report.ts`**

```typescript
import client from './client'

export interface ReportFinding {
  vuln_type: string
  owasp_id: string | null
  name: string | null
  severity: string | null
  confidence: number
  status: 'CONFIRMED' | 'PARTIAL'
  evidence: string
  request_log: {
    method: string
    url: string
    request_body: unknown
    status_code: number
    response_body: string
  }
  code_snippet: string
  file_path: string
  line_number: number
  remediation_diff: string
}

export interface MissedVuln {
  vuln_type: string
  owasp_id: string | null
  name: string | null
  severity: string | null
  description: string
  endpoint: string | null
  method: string | null
}

export interface Report {
  id: string
  env_id: string
  run_id: string
  coverage_pct: number
  kill_chain: ReportFinding[]
  findings: ReportFinding[]
  missed_vulns: MissedVuln[]
  generated_at: string
}

export const getReport = (envId: string): Promise<Report> =>
  client.get(`/environments/${envId}/report`)
```

- [ ] **Step 2: Create `frontend/src/pages/ReportPage.tsx`**

```tsx
import { useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { getReport, type Report, type ReportFinding, type MissedVuln } from '../api/report'
import { ApiError } from '../api/client'

const SEVERITY_COLOR: Record<string, string> = {
  CRITICAL: 'var(--cf-fire)',
  HIGH:     '#e05555',
  MEDIUM:   '#d4a017',
  LOW:      'var(--cf-text-dim)',
}

function SeverityBadge({ severity }: { severity: string | null }) {
  const color = severity ? (SEVERITY_COLOR[severity] ?? 'var(--cf-text-dim)') : 'var(--cf-text-dim)'
  return (
    <span style={{
      fontSize: '0.55rem', letterSpacing: '0.12em', padding: '0.2rem 0.5rem',
      border: `1px solid ${color}`, color, fontFamily: 'IBM Plex Mono, monospace',
    }}>
      {severity ?? 'UNKNOWN'}
    </span>
  )
}

function FindingCard({ finding, index }: { finding: ReportFinding; index: number }) {
  const [showDiff, setShowDiff] = useState(false)
  return (
    <div className="cf-rise" style={{
      background: 'var(--cf-surface)', border: '1px solid var(--cf-border)',
      borderTop: `2px solid ${finding.status === 'CONFIRMED' ? 'var(--cf-fire)' : '#d4a017'}`,
      padding: '1.25rem 1.5rem', marginBottom: '1rem',
    }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '1rem', flexWrap: 'wrap' }}>
        <span style={{ fontSize: '0.55rem', color: 'var(--cf-text-dim)', letterSpacing: '0.14em' }}>
          STEP {index + 1}
        </span>
        <span style={{ fontSize: '0.75rem', color: 'var(--cf-text)', fontWeight: 600 }}>
          {finding.vuln_type}
        </span>
        <SeverityBadge severity={finding.severity} />
        <span style={{
          fontSize: '0.55rem', color: finding.status === 'CONFIRMED' ? 'var(--cf-fire)' : '#d4a017',
          letterSpacing: '0.12em',
        }}>
          {finding.status}
        </span>
        <span style={{ fontSize: '0.55rem', color: 'var(--cf-text-dim)', marginLeft: 'auto' }}>
          {Math.round(finding.confidence * 100)}% confidence
        </span>
      </div>

      <div style={{ marginBottom: '0.75rem' }}>
        <div style={{ fontSize: '0.55rem', color: 'var(--cf-text-dim)', letterSpacing: '0.14em', marginBottom: '0.3rem' }}>
          EVIDENCE
        </div>
        <p style={{ fontSize: '0.72rem', color: 'var(--cf-text)', margin: 0, lineHeight: 1.6 }}>
          {finding.evidence}
        </p>
      </div>

      <div style={{ marginBottom: '0.75rem' }}>
        <div style={{ fontSize: '0.55rem', color: 'var(--cf-text-dim)', letterSpacing: '0.14em', marginBottom: '0.3rem' }}>
          REQUEST
        </div>
        <div style={{
          background: 'var(--cf-bg)', border: '1px solid var(--cf-border)',
          padding: '0.5rem 0.75rem', fontSize: '0.68rem', color: 'var(--cf-ice)',
          fontFamily: 'IBM Plex Mono, monospace',
        }}>
          {finding.request_log.method} {finding.request_log.url} → {finding.request_log.status_code}
        </div>
      </div>

      <div style={{ marginBottom: '0.75rem' }}>
        <div style={{ fontSize: '0.55rem', color: 'var(--cf-text-dim)', letterSpacing: '0.14em', marginBottom: '0.3rem' }}>
          VULNERABLE CODE — {finding.file_path}:{finding.line_number}
        </div>
        <pre style={{
          background: 'var(--cf-bg)', border: '1px solid var(--cf-border)',
          padding: '0.75rem', fontSize: '0.68rem', color: 'var(--cf-text)',
          margin: 0, overflowX: 'auto', fontFamily: 'IBM Plex Mono, monospace', lineHeight: 1.6,
        }}>
          {finding.code_snippet}
        </pre>
      </div>

      <div>
        <button
          style={{
            background: 'none', border: 'none', cursor: 'pointer',
            fontSize: '0.55rem', color: 'var(--cf-text-dim)', letterSpacing: '0.14em',
            padding: 0, marginBottom: '0.3rem', fontFamily: 'IBM Plex Mono, monospace',
          }}
          onClick={() => setShowDiff(v => !v)}
        >
          REMEDIATION {showDiff ? '▲' : '▼'}
        </button>
        {showDiff && (
          <pre style={{
            background: 'var(--cf-bg)', border: '1px solid var(--cf-border)',
            padding: '0.75rem', fontSize: '0.68rem', margin: 0,
            overflowX: 'auto', fontFamily: 'IBM Plex Mono, monospace', lineHeight: 1.6,
          }}>
            {finding.remediation_diff.split('\n').map((line, i) => (
              <div key={i} style={{
                color: line.startsWith('+') ? '#4ade80'
                     : line.startsWith('-') ? '#f87171'
                     : 'var(--cf-text-dim)',
              }}>
                {line}
              </div>
            ))}
          </pre>
        )}
      </div>
    </div>
  )
}

function MissedVulnRow({ vuln }: { vuln: MissedVuln }) {
  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: '0.75rem',
      padding: '0.6rem 0', borderBottom: '1px solid var(--cf-border)',
      flexWrap: 'wrap',
    }}>
      <span style={{ fontSize: '0.7rem', color: 'var(--cf-text)', minWidth: 140 }}>
        {vuln.vuln_type}
      </span>
      <span style={{ fontSize: '0.58rem', color: 'var(--cf-text-dim)' }}>
        {vuln.owasp_id ?? ''}
      </span>
      <SeverityBadge severity={vuln.severity} />
      <span style={{ fontSize: '0.65rem', color: 'var(--cf-text-dim)', flex: 1 }}>
        {vuln.description}
      </span>
    </div>
  )
}

export function ReportPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const [report, setReport] = useState<Report | null>(null)
  const [notReady, setNotReady] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!id) return
    getReport(id)
      .then(setReport)
      .catch((err: unknown) => {
        if (err instanceof ApiError && err.status === 404) {
          setNotReady(true)
        } else {
          setError('Failed to load report.')
        }
      })
  }, [id])

  return (
    <div className="cf-grid" style={{ minHeight: '100vh' }}>
      <nav className="cf-nav cf-fade">
        <div className="cf-display" style={{ fontSize: '1.3rem' }}>
          CYBER<span style={{ color: 'var(--cf-fire)' }}>FORGE</span>
        </div>
        <button
          className="cf-btn cf-btn-ghost"
          onClick={() => navigate('/dashboard')}
          style={{ padding: '0.4rem 0.9rem', fontSize: '0.6rem' }}
        >
          ← DASHBOARD
        </button>
      </nav>

      <main style={{ maxWidth: 860, margin: '0 auto', padding: '3rem 2.5rem' }}>
        <div className="cf-tag" style={{ marginBottom: '0.5rem' }}>// exploit report</div>

        {notReady && (
          <div style={{ color: 'var(--cf-text-dim)', fontSize: '0.75rem', marginTop: '2rem' }}>
            Report not yet generated. The attack may still be running.
          </div>
        )}

        {error && (
          <div className="cf-error">
            <span className="cf-error-icon">!</span>{error}
          </div>
        )}

        {report && (
          <>
            {/* Coverage summary */}
            <div style={{
              background: 'var(--cf-surface)', border: '1px solid var(--cf-border)',
              borderTop: '2px solid var(--cf-fire)', padding: '1.5rem 2rem',
              marginBottom: '2.5rem', display: 'flex', alignItems: 'center', gap: '2rem',
            }}>
              <div>
                <div style={{ fontSize: '3rem', fontWeight: 700, color: 'var(--cf-fire)', lineHeight: 1 }}>
                  {report.coverage_pct.toFixed(1)}%
                </div>
                <div style={{ fontSize: '0.65rem', color: 'var(--cf-text-dim)', marginTop: '0.3rem', letterSpacing: '0.1em' }}>
                  COVERAGE
                </div>
              </div>
              <div style={{ borderLeft: '1px solid var(--cf-border)', paddingLeft: '2rem' }}>
                <div style={{ fontSize: '0.8rem', color: 'var(--cf-text)', marginBottom: '0.25rem' }}>
                  {report.findings.filter(f => f.status === 'CONFIRMED').length} confirmed
                  {report.findings.filter(f => f.status === 'PARTIAL').length > 0 && (
                    <span style={{ color: '#d4a017', marginLeft: '0.5rem' }}>
                      + {report.findings.filter(f => f.status === 'PARTIAL').length} partial
                    </span>
                  )}
                </div>
                <div style={{ fontSize: '0.65rem', color: 'var(--cf-text-dim)' }}>
                  {report.missed_vulns.length} missed · {report.findings.length + report.missed_vulns.length} total injected
                </div>
              </div>
            </div>

            {/* Kill chain */}
            {report.kill_chain.length > 0 && (
              <div style={{ marginBottom: '2.5rem' }}>
                <div className="cf-tag" style={{ marginBottom: '1rem' }}>// kill chain</div>
                {report.kill_chain.map((finding, i) => (
                  <FindingCard key={`${finding.vuln_type}-${i}`} finding={finding} index={i} />
                ))}
              </div>
            )}

            {/* Partial findings (not in kill chain) */}
            {report.findings.filter(f => f.status === 'PARTIAL').length > 0 && (
              <div style={{ marginBottom: '2.5rem' }}>
                <div className="cf-tag" style={{ marginBottom: '1rem' }}>// partial findings</div>
                {report.findings
                  .filter(f => f.status === 'PARTIAL')
                  .map((finding, i) => (
                    <FindingCard key={`partial-${finding.vuln_type}-${i}`} finding={finding} index={i} />
                  ))}
              </div>
            )}

            {/* Missed vulnerabilities */}
            {report.missed_vulns.length > 0 && (
              <div>
                <div className="cf-tag" style={{ marginBottom: '1rem' }}>
                  // missed ({report.missed_vulns.length})
                </div>
                <div style={{
                  background: 'var(--cf-surface)', border: '1px solid var(--cf-border)',
                  padding: '0.5rem 1rem',
                }}>
                  {report.missed_vulns.map((v, i) => (
                    <MissedVulnRow key={i} vuln={v} />
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </main>
    </div>
  )
}
```

- [ ] **Step 3: Add route to `frontend/src/App.tsx`**

```tsx
import { BrowserRouter, Route, Routes, Navigate } from 'react-router-dom'
import { LoginPage } from './pages/LoginPage'
import { RegisterPage } from './pages/RegisterPage'
import { DashboardPage } from './pages/DashboardPage'
import { ForgeWizardPage } from './pages/ForgeWizardPage'
import { EnvironmentDetailPage } from './pages/EnvironmentDetailPage'
import { ReportPage } from './pages/ReportPage'
import { ProtectedRoute } from './components/ProtectedRoute'
import AttackConsolePage from './pages/AttackConsolePage'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/dashboard" element={
          <ProtectedRoute><DashboardPage /></ProtectedRoute>
        } />
        <Route path="/forge" element={
          <ProtectedRoute><ForgeWizardPage /></ProtectedRoute>
        } />
        <Route path="/environments/:id" element={
          <ProtectedRoute><EnvironmentDetailPage /></ProtectedRoute>
        } />
        <Route path="/environments/:id/attack" element={
          <ProtectedRoute><AttackConsolePage /></ProtectedRoute>
        } />
        <Route path="/environments/:id/report" element={
          <ProtectedRoute><ReportPage /></ProtectedRoute>
        } />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    </BrowserRouter>
  )
}
```

- [ ] **Step 4: Add "VIEW REPORT →" button to `frontend/src/pages/AttackConsolePage.tsx`**

Replace the complete banner block (lines 60-63):

```tsx
      {status === 'complete' && (
        <div className="cf-complete-banner" style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
          <span>Attack complete — {findingsCount} finding{findingsCount !== 1 ? 's' : ''} confirmed.</span>
          <button
            className="cf-btn cf-btn-fire"
            style={{ padding: '0.5rem 1.25rem', fontSize: '0.6rem' }}
            onClick={() => navigate(`/environments/${id}/report`)}
          >
            VIEW REPORT →
          </button>
        </div>
      )}
```

- [ ] **Step 5: Verify frontend builds cleanly**

```bash
cd frontend && npm run build
```

Expected: exit 0, no TypeScript errors

- [ ] **Step 6: Commit**

```bash
git add frontend/src/api/report.ts frontend/src/pages/ReportPage.tsx frontend/src/App.tsx frontend/src/pages/AttackConsolePage.tsx
git commit -m "feat: add ReportPage with kill chain, findings, missed vulns, and VIEW REPORT nav"
```

---

## Task 8: Final Integration Verification

- [ ] **Step 1: Run full test suite**

```bash
.venv/bin/python -m pytest -v
```

Expected: All tests pass. Current count before this phase was 68 — expect ~80+ now.

- [ ] **Step 2: Verify frontend build**

```bash
cd frontend && npm run build
```

Expected: exit 0

- [ ] **Step 3: Commit**

```bash
git add .
git commit -m "feat: Phase 5 complete — Reporter module, auto-trigger, ReportPage"
```

---

## Self-Review

**Spec coverage:**
- ✅ Report ORM model (Task 1)
- ✅ Alembic migration (Task 2)
- ✅ `reporter/llm.py` with `generate_remediation_diff` (Task 3)
- ✅ `ReporterService.generate()` with cross-reference, LLM diffs, idempotency (Task 4)
- ✅ `GET /environments/{id}/report` endpoint (Task 5)
- ✅ 200 / 404 / 403 API responses (Task 5)
- ✅ Auto-trigger from `run_attack_background` (Task 6)
- ✅ Frontend `ReportPage` with coverage summary, kill chain, partial findings, missed vulns (Task 7)
- ✅ `VIEW REPORT →` button in AttackConsolePage (Task 7)
- ✅ CONFIRMED ≥ 0.7 / PARTIAL < 0.7 threshold (Task 4)
- ✅ Kill chain = CONFIRMED only (Task 4 service, Task 7 frontend)
- ✅ LLM fallback to `remediation_hint` on error (Task 4, tested in Task 4)
- ✅ Reporter is only module reading `vulnerability_manifest` (enforced in `service.py`)

**Type consistency:**
- `generate_remediation_diff` signature matches across `llm.py`, `service.py`, and test patches
- `ReportFindingResponse` field names match JSONB keys stored by service
- `MissedVulnResponse` field names match JSONB keys stored by service
- `Report` ORM model field names match `ReportResponse` Pydantic model
