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
