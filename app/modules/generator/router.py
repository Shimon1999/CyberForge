import uuid
from pathlib import Path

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
from app.shared.deps import get_current_user
from app.shared.exceptions import NotFoundError

router = APIRouter(prefix="/environments", tags=["environments"])


def _svc(db: AsyncSession = Depends(get_db)) -> GeneratorService:
    return GeneratorService(db=db, templates_dir=Path("templates"))


@router.post("", status_code=202, response_model=EnvironmentResponse)
async def create_environment(
    body: CreateEnvironmentRequest,
    background_tasks: BackgroundTasks,
    svc: GeneratorService = Depends(_svc),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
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

    background_tasks.add_task(
        svc.generate,
        app_type=body.app_type,
        vuln_types=body.vuln_types,
        ttl_minutes=body.ttl_minutes,
        org_id=body.org_id,
        user_id=current_user.id,
    )

    return env


@router.get("/{env_id}", response_model=EnvironmentResponse)
async def get_environment(
    env_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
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
):
    q = select(Environment).where(Environment.org_id == org_id)
    if status:
        q = q.where(Environment.status == status)
    total_q = select(func.count()).select_from(q.subquery())
    total = (await db.execute(total_q)).scalar_one()
    items = (await db.execute(q.offset(offset).limit(limit))).scalars().all()
    return EnvironmentListResponse(items=list(items), total=total)
