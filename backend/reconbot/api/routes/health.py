"""Health and readiness."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends

from reconbot.api.deps import inject_settings
from reconbot.api.schemas import HealthResponse
from reconbot.config import Settings
from reconbot.db.schema import init_db

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health(settings: Settings = Depends(inject_settings)) -> HealthResponse:
    db_ok = False
    try:
        settings.database_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(settings.database_path))
        try:
            init_db(conn)
            conn.execute("SELECT 1").fetchone()
            db_ok = True
        finally:
            conn.close()
    except OSError:
        db_ok = False

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        database_path=str(settings.database_path),
        database_ok=db_ok,
    )
