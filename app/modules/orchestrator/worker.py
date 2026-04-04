import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models.environment import Environment
from app.modules.orchestrator.service import OrchestratorService

logger = logging.getLogger(__name__)


async def start_ttl_worker() -> None:
    """Background task started in FastAPI lifespan. Polls every 60s for expired environments."""
    while True:
        await asyncio.sleep(60)
        try:
            async with AsyncSessionLocal() as db:
                result = await db.execute(
                    select(Environment).where(
                        Environment.ttl_expires_at < datetime.now(timezone.utc),
                        Environment.status.notin_(["EXPIRED", "ERROR"]),
                    )
                )
                expired = result.scalars().all()
                for env in expired:
                    svc = OrchestratorService(db)
                    await svc.teardown(env.id)
        except Exception:
            logger.exception("TTL worker encountered an error")
