import logging
from contextlib import asynccontextmanager

logging.basicConfig(level=logging.INFO)

from fastapi import FastAPI

from app.modules.agent.router import router as agent_router
from app.modules.auth.router import orgs_router, router as auth_router
from app.modules.generator.router import router as generator_router
from app.modules.orchestrator.router import router as orchestrator_router
from app.modules.orchestrator.worker import start_ttl_worker
from app.modules.reporter.router import router as reporter_router
from app.shared.exceptions import AppError, app_error_handler

import app.models.agent  # noqa: F401 — registers ORM models with Base.metadata
import app.models.report  # noqa: F401


@asynccontextmanager
async def lifespan(app: FastAPI):
    import asyncio
    task = asyncio.create_task(start_ttl_worker())
    yield
    task.cancel()


def create_app() -> FastAPI:
    app = FastAPI(title="CyberForge", version="0.1.0", lifespan=lifespan)
    app.add_exception_handler(AppError, app_error_handler)
    app.include_router(auth_router)
    app.include_router(orgs_router)
    app.include_router(generator_router)
    app.include_router(orchestrator_router)
    app.include_router(agent_router)
    app.include_router(reporter_router)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app


app = create_app()
