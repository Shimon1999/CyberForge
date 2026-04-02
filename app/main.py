from fastapi import FastAPI

from app.shared.exceptions import AppError, app_error_handler


def create_app() -> FastAPI:
    app = FastAPI(title="CyberForge", version="0.1.0")
    app.add_exception_handler(AppError, app_error_handler)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app


app = create_app()
