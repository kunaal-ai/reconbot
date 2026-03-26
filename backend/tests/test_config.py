"""Milestone 0: settings load from defaults and environment."""

from pathlib import Path

from reconbot.config import Settings


def test_defaults_use_repo_data_paths(monkeypatch: object) -> None:
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.delenv("INTERNAL_TRADES_PATH", raising=False)
    monkeypatch.delenv("EXTERNAL_TRADES_PATH", raising=False)
    monkeypatch.delenv("QUARANTINE_DIR", raising=False)
    monkeypatch.delenv("MATCH_RATE_SLA", raising=False)
    monkeypatch.delenv("RUN_ON_START", raising=False)
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.delenv("SCHEDULE_ENABLED", raising=False)
    monkeypatch.delenv("SCHEDULE_TIMEZONE", raising=False)
    monkeypatch.delenv("SCHEDULE_HOUR", raising=False)
    monkeypatch.delenv("SCHEDULE_MINUTE", raising=False)
    monkeypatch.delenv("EXPORT_HANDOFF_ENABLED", raising=False)
    monkeypatch.delenv("EXPORTS_DIR", raising=False)
    s = Settings()
    assert s.database_path.name == "recon_history.db"
    assert s.internal_trades_path.name == "internal_trades.csv"
    assert s.external_trades_path.name == "external_trades.csv"
    assert s.database_path.parent.name == "data"
    assert s.quarantine_dir.name == "quarantine"
    assert s.match_rate_sla == 98.0
    assert s.run_on_start is False
    assert "5173" in s.cors_origins
    assert s.schedule_enabled is False
    assert s.schedule_timezone == "UTC"
    assert s.schedule_hour == 6
    assert s.schedule_minute == 0
    assert s.export_handoff_enabled is True
    assert s.exports_dir.name == "exports"


def test_env_overrides(monkeypatch: object) -> None:
    monkeypatch.setenv("MATCH_RATE_SLA", "95.5")
    monkeypatch.setenv("RUN_ON_START", "true")
    s = Settings()
    assert s.match_rate_sla == 95.5
    assert s.run_on_start is True


def test_database_path_from_env(monkeypatch: object, tmp_path: Path) -> None:
    custom = tmp_path / "custom.db"
    monkeypatch.setenv("DATABASE_PATH", str(custom))
    s = Settings()
    assert s.database_path == custom
