"""FastAPI dependencies."""

from __future__ import annotations

from fastapi import Depends

from reconbot.config import Settings, get_settings
from reconbot.db.repository import ReconRepository


def inject_settings() -> Settings:
    return get_settings()


def inject_repository(settings: Settings = Depends(inject_settings)) -> ReconRepository:
    return ReconRepository(settings.database_path)
