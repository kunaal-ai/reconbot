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
    schedule_enabled: bool = Field(
        default=False,
        description="When true, start APScheduler inside the API process (see also reconbot-run scheduler)",
    )
    schedule_timezone: str = Field(
        default="UTC",
        description="IANA timezone for the daily schedule (e.g. UTC, America/New_York)",
    )
    schedule_hour: int = Field(default=6, ge=0, le=23, description="Local hour for daily job")
    schedule_minute: int = Field(default=0, ge=0, le=59, description="Local minute for daily job")
    export_handoff_enabled: bool = Field(
        default=True,
        description="Write Tableau/BI CSV handoff after each pipeline run and via export endpoint",
    )
    exports_dir: Path = Field(
        default_factory=lambda: _repo_root() / "exports",
        description="Directory for run_*_summary.csv and run_*_breaks.csv",
    )

    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


def get_settings() -> Settings:
    return Settings()
