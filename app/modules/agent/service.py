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

        except Exception as exc:
            logger.exception("[agent_service] %s — run failed: %s", run_id, exc)
            run.status = "ERROR"
            await self._db.commit()
            return

        # Reporter generation is non-fatal — a failure here does not mark the run as ERROR
        try:
            await ReporterService(self._db).generate(env_id, run_id)
        except Exception as exc:
            logger.exception("[agent_service] %s — report generation failed: %s", run_id, exc)
