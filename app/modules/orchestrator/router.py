import uuid

from fastapi import Depends
from fastapi.routing import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.environment import Environment
from app.models.user import User
from app.modules.orchestrator.service import OrchestratorService
from app.shared.deps import get_current_user
from app.shared.exceptions import NotFoundError

router = APIRouter(prefix="/environments", tags=["environments"])


def _svc(db: AsyncSession = Depends(get_db)) -> OrchestratorService:
    return OrchestratorService(db=db)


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
