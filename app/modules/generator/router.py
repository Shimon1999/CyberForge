import logging
import uuid
from pathlib import Path

logger = logging.getLogger(__name__)

from fastapi import BackgroundTasks, Depends
from fastapi.routing import APIRouter
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.environment import Environment
from app.models.user import User
from app.modules.generator.schemas import (
    CreateEnvironmentRequest,
    EnvironmentListResponse,
    EnvironmentResponse,
)
from app.modules.generator.service import GeneratorService
from app.modules.orchestrator.service import OrchestratorService
from app.shared.deps import get_current_user
from app.shared.exceptions import NotFoundError

router = APIRouter(prefix="/environments", tags=["environments"])


async def _run_pipeline(
    env_id: uuid.UUID,
    gen_svc: GeneratorService,
    orch_svc: OrchestratorService,
) -> None:
    """Background task: generate → deploy. Owns the pipeline; neither module imports the other."""
    try:
        logger.info("[pipeline] %s — starting generation", env_id)
        await gen_svc.generate_for_env(env_id)
        env = await gen_svc.get_env(env_id)
        logger.info("[pipeline] %s — generation done, status=%s", env_id, env.status if env else "None")
        if env is not None and env.status == "COMPLETED":
            logger.info("[pipeline] %s — starting deploy", env_id)
            await orch_svc.deploy(env_id)
            env = await gen_svc.get_env(env_id)
            logger.info("[pipeline] %s — deploy done, status=%s", env_id, env.status if env else "None")
    except Exception:
        logger.exception("[pipeline] %s — unhandled exception", env_id)


@router.post("", status_code=202, response_model=EnvironmentResponse)
async def create_environment(
    body: CreateEnvironmentRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Environment:
    gen_svc = GeneratorService(db=db, templates_dir=Path("templates"))
    orch_svc = OrchestratorService(db=db)

    env = Environment(
        org_id=body.org_id,
        created_by=current_user.id,
        app_type=body.app_type,
        status="GENERATING",
        vuln_types=body.vuln_types,
        ttl_minutes=body.ttl_minutes,
    )
    db.add(env)
    await db.commit()
    await db.refresh(env)

    background_tasks.add_task(_run_pipeline, env.id, gen_svc, orch_svc)
    return env


@router.get("/{env_id}", response_model=EnvironmentResponse)
async def get_environment(
    env_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Environment:
    env = await db.get(Environment, env_id)
    if env is None:
        raise NotFoundError("Environment not found")
    return env


@router.get("", response_model=EnvironmentListResponse)
async def list_environments(
    org_id: uuid.UUID,
    status: str | None = None,
    limit: int = 20,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EnvironmentListResponse:
    q = select(Environment).where(Environment.org_id == org_id)
    if status:
        q = q.where(Environment.status == status)
    total_q = select(func.count()).select_from(q.subquery())
    total = (await db.execute(total_q)).scalar_one()
    items = (await db.execute(q.offset(offset).limit(limit))).scalars().all()
    return EnvironmentListResponse(items=list(items), total=total)
