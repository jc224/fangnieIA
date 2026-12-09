from fastapi import FastAPI

from app.api.v1 import health


def create_app() -> FastAPI:
    app = FastAPI(title="FANGNI AI")
    app.include_router(health.router, prefix="/api/v1", tags=["health"])
    return app


app = create_app()
