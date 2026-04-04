import uuid

import redis.asyncio as aioredis
from fastapi import BackgroundTasks, Depends, WebSocket, WebSocketDisconnect
from fastapi.routing import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.environment import Environment
from app.models.user import User
from app.modules.agent.schemas import (
    AddHintRequest,
    AgentFindingResponse,
    AgentRunResponse,
    AttackStatusResponse,
    StartAttackRequest,
)
from app.modules.agent.service import AgentService
from app.modules.agent.streamer import CHANNEL_PREFIX
from app.shared.deps import get_current_user
from app.shared.exceptions import NotFoundError

router = APIRouter(prefix="/environments", tags=["agent"])


def _svc(db: AsyncSession = Depends(get_db)) -> AgentService:
    return AgentService(db=db)


@router.post("/{env_id}/attack", status_code=202, response_model=AgentRunResponse)
async def start_attack(
    env_id: uuid.UUID,
    body: StartAttackRequest,
    background_tasks: BackgroundTasks,
    svc: AgentService = Depends(_svc),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AgentRunResponse:
    env = await db.get(Environment, env_id)
    if env is None:
        raise NotFoundError("Environment not found")

    run = await svc.start_attack(env_id, body.hints)

    background_tasks.add_task(
        svc.run_attack_background,
        run_id=run.id,
        env_id=env_id,
        target_url=env.target_url,
        app_type=env.app_type,
        hints=body.hints,
    )
    return AgentRunResponse.model_validate(run)


@router.get("/{env_id}/attack", response_model=AttackStatusResponse)
async def get_attack_status(
    env_id: uuid.UUID,
    svc: AgentService = Depends(_svc),
    current_user: User = Depends(get_current_user),
) -> AttackStatusResponse:
    run, findings = await svc.get_status(env_id)
    return AttackStatusResponse(
        run=AgentRunResponse.model_validate(run),
        findings=[AgentFindingResponse.model_validate(f) for f in findings],
    )


@router.post("/{env_id}/attack/hints", response_model=AgentRunResponse)
async def add_hint(
    env_id: uuid.UUID,
    body: AddHintRequest,
    svc: AgentService = Depends(_svc),
    current_user: User = Depends(get_current_user),
) -> AgentRunResponse:
    run = await svc.add_hint(env_id, body.hint)
    return AgentRunResponse.model_validate(run)


@router.delete("/{env_id}/attack", status_code=204)
async def stop_attack(
    env_id: uuid.UUID,
    svc: AgentService = Depends(_svc),
    current_user: User = Depends(get_current_user),
) -> None:
    await svc.stop_attack(env_id)


@router.websocket("/{env_id}/attack/stream")
async def attack_stream(env_id: uuid.UUID, websocket: WebSocket) -> None:
    """Stream real-time attack step cards via Redis pub/sub."""
    await websocket.accept()
    channel = f"{CHANNEL_PREFIX}{env_id}"

    r = aioredis.from_url(settings.redis_url, decode_responses=True)
    pubsub = r.pubsub()
    await pubsub.subscribe(channel)

    try:
        async for message in pubsub.listen():
            if message["type"] == "message":
                await websocket.send_text(message["data"])
    except WebSocketDisconnect:
        pass
    finally:
        await pubsub.unsubscribe(channel)
        await r.aclose()
