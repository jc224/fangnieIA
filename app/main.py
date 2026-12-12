import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.v1 import (
    admin,
    approvals,
    auth,
    catalog,
    dashboard,
    health,
    leads,
    payments,
    quotes,
    social,
    tasks,
    tiktok,
)
from app.api.webhooks import djomy, meta
from app.core.errors import AppError


async def handle_app_error(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, AppError)
    return JSONResponse({"detail": error.detail}, status_code=error.status_code)


def create_app() -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    app = FastAPI(title="Fangnie")
    app.add_exception_handler(AppError, handle_app_error)
    app.include_router(health.router, prefix="/api/v1", tags=["health"])
    app.include_router(auth.router, prefix="/api/v1", tags=["auth"])
    app.include_router(approvals.router, prefix="/api/v1", tags=["approvals"])
    app.include_router(admin.router, prefix="/api/v1", tags=["admin"])
    app.include_router(social.router, prefix="/api/v1", tags=["social"])
    app.include_router(tiktok.router, prefix="/api/v1", tags=["social"])
    app.include_router(leads.router, prefix="/api/v1", tags=["leads"])
    app.include_router(catalog.router, prefix="/api/v1", tags=["catalog"])
    app.include_router(quotes.router, prefix="/api/v1", tags=["quotes"])
    app.include_router(payments.router, prefix="/api/v1", tags=["payments"])
    app.include_router(dashboard.router, prefix="/api/v1", tags=["dashboard"])
    app.include_router(tasks.router, prefix="/api/v1", tags=["tasks"])
    app.include_router(djomy.router, include_in_schema=False)
    app.include_router(meta.router, include_in_schema=False)
    return app


app = create_app()
