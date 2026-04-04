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
            await self._db.execute(
                select(Report).where(Report.env_id == env_id, Report.run_id == run_id)
            )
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
        matched_count = 0
        report_findings: list[dict] = []

        for finding in findings_rows:
            manifest_entry = manifest_by_type.get(finding.vuln_type)
            status = "CONFIRMED" if finding.confidence >= 0.7 else "PARTIAL"
            if manifest_entry:
                matched_types.add(finding.vuln_type)
                matched_count += 1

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
        coverage_pct = round(matched_count / total_injected * 100, 1) if total_injected > 0 else 0.0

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
