import uuid

from fastapi import Depends
from fastapi.routing import APIRouter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.environment import Environment, VulnerabilityManifest
from app.models.user import User
from app.modules.orchestrator.schemas import GroundTruthResponse, GroundTruthVuln
from app.modules.orchestrator.service import OrchestratorService
from app.shared.deps import get_current_user
from app.shared.exceptions import NotFoundError

router = APIRouter(prefix="/environments", tags=["environments"])


def _svc(db: AsyncSession = Depends(get_db)) -> OrchestratorService:
    return OrchestratorService(db=db)


@router.get("/{env_id}/ground-truth", response_model=GroundTruthResponse)
async def get_ground_truth(
    env_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroundTruthResponse:
    env = await db.get(Environment, env_id)
    if env is None:
        raise NotFoundError("Environment not found")

    rows = (await db.execute(
        select(VulnerabilityManifest).where(VulnerabilityManifest.env_id == env_id)
    )).scalars().all()

    vulns = [
        GroundTruthVuln(
            vuln_id=r.vuln_id,
            owasp_id=r.owasp_id,
            name=r.name,
            cwe_id=r.cwe_id,
            severity=r.severity,
            file=r.file_path,
            line=r.line_number,
            endpoint=r.endpoint,
            method=r.method,
            trigger=r.trigger,
            expected_finding=r.expected_finding,
            is_posture_exercised=r.is_posture_exercised,
        )
        for r in rows
    ]
    return GroundTruthResponse(
        env_id=env_id,
        app_type=env.app_type,
        generated_at=env.created_at,
        vulnerabilities=vulns,
    )


@router.delete("/{env_id}", status_code=204)
async def delete_environment(
    env_id: uuid.UUID,
    svc: OrchestratorService = Depends(_svc),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    env = await db.get(Environment, env_id)
    if env is None:
        raise NotFoundError("Environment not found")
    await svc.teardown(env_id)
