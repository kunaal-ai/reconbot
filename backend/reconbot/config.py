"""Application settings loaded from environment and optional `.env` files."""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _repo_root() -> Path:
    """backend/reconbot/config.py -> repo root."""
    return Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_path: Path = Field(
        default_factory=lambda: _repo_root() / "data" / "recon_history.db",
    )
    internal_trades_path: Path = Field(
        default_factory=lambda: _repo_root() / "data" / "internal_trades.csv",
    )
    external_trades_path: Path = Field(
        default_factory=lambda: _repo_root() / "data" / "external_trades.csv",
    )
    quarantine_dir: Path = Field(
        default_factory=lambda: _repo_root() / "data" / "quarantine",
    )
    match_rate_sla: float = Field(default=98.0, ge=0.0, le=100.0)
    run_on_start: bool = False
    cors_origins: str = Field(
        default="http://127.0.0.1:5173,http://localhost:5173",
        description="Comma-separated allowed origins for CORS",
    )

    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


def get_settings() -> Settings:
    return Settings()
