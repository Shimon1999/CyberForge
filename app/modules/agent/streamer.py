import json
import logging

import redis.asyncio as aioredis

from app.config import settings

logger = logging.getLogger(__name__)

CHANNEL_PREFIX = "agent:run:"


class WebSocketStreamer:
    """Publishes step events to Redis pub/sub channel agent:run:{env_id}."""

    def __init__(self, run_id: str, env_id: str | None = None) -> None:
        self._run_id = run_id
        # Use env_id as channel so frontend can subscribe before run starts
        self._channel = f"{CHANNEL_PREFIX}{env_id or run_id}"

    async def push(self, event: dict) -> None:
        try:
            r = aioredis.from_url(settings.redis_url, decode_responses=True)
            async with r:
                await r.publish(self._channel, json.dumps(event))
        except Exception as exc:
            logger.warning("[streamer] %s — publish failed: %s", self._run_id, exc)

    async def push_step(
        self,
        step_number: int,
        thought: str,
        action: str,
        observation: str,
        finding: dict | None = None,
    ) -> None:
        await self.push({
            "type": "step",
            "step_number": step_number,
            "thought": thought,
            "action": action,
            "observation": observation,
            "finding": finding,
            "status": "RUNNING",
        })

    async def push_complete(self, findings_count: int) -> None:
        await self.push({
            "type": "complete",
            "findings_count": findings_count,
            "status": "COMPLETED",
        })

    async def push_error(self, message: str) -> None:
        await self.push({
            "type": "error",
            "message": message,
            "status": "ERROR",
        })
