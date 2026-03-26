"""FastAPI application factory."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from reconbot.api.deps import inject_settings
from reconbot.api.routes import health, metrics, runs
from reconbot.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        sched = None
        if settings.schedule_enabled:
            from reconbot.scheduler import create_background_scheduler

            sched = create_background_scheduler(settings)
            sched.start()
        try:
            yield
        finally:
            if sched is not None:
                sched.shutdown(wait=False)

    app = FastAPI(title="ReconBot API", version="0.3.0", lifespan=lifespan)

    def bound_settings() -> Settings:
        return settings

    app.dependency_overrides[inject_settings] = bound_settings

    origins = settings.cors_origin_list()
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    app.include_router(health.router)
    app.include_router(runs.router)
    app.include_router(metrics.router)

    return app
