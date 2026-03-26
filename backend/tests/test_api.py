"""Milestone 6: FastAPI routes."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from reconbot.config import Settings
from reconbot.datagen import generate_trade_files
from reconbot.main import create_app


def _app_with_data(
    tmp_path: Path,
    *,
    export_handoff_enabled: bool = True,
    exports_dir: Path | None = None,
):
    internal = tmp_path / "internal_trades.csv"
    external = tmp_path / "external_trades.csv"
    generate_trade_files(
        80,
        error_rate=0.03,
        seed=11,
        as_of=pd.Timestamp("2025-03-01"),
        internal_path=internal,
        external_path=external,
    )
    db = tmp_path / "hist.db"
    qdir = tmp_path / "quarantine"
    exdir = exports_dir if exports_dir is not None else tmp_path / "exports"
    settings = Settings(
        database_path=db,
        internal_trades_path=internal,
        external_trades_path=external,
        quarantine_dir=qdir,
        exports_dir=exdir,
        export_handoff_enabled=export_handoff_enabled,
    )
    return create_app(settings), settings


def test_health_includes_db_ping(tmp_path: Path) -> None:
    settings = Settings(
        database_path=tmp_path / "db.sqlite",
        internal_trades_path=tmp_path / "i.csv",
        external_trades_path=tmp_path / "e.csv",
        quarantine_dir=tmp_path / "q",
    )
    app = create_app(settings)
    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["database_ok"] is True
    assert body["status"] == "ok"


def test_post_get_runs_and_breaks(tmp_path: Path) -> None:
    app, settings = _app_with_data(tmp_path)
    client = TestClient(app)

    pr = client.post("/runs/", json={})
    assert pr.status_code == 201
    data = pr.json()
    assert data["run_id"] == 1
    assert data["status"] == "completed"
    assert "summary" in data

    lr = client.get("/runs/")
    assert lr.status_code == 200
    items = lr.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == 1

    gr = client.get("/runs/1")
    assert gr.status_code == 200
    assert gr.json()["matched"] == data["summary"]["matched"]

    br = client.get("/runs/1/breaks", params={"limit": 10})
    assert br.status_code == 200
    bjot = br.json()
    assert bjot["total"] >= 0
    assert "items" in bjot


def test_metrics_trend_and_counterparties(tmp_path: Path) -> None:
    app, _ = _app_with_data(tmp_path)
    client = TestClient(app)
    client.post("/runs/", json={"as_of": str(date.today())})

    tr = client.get("/metrics/trend", params={"days": 30})
    assert tr.status_code == 200
    pts = tr.json()
    assert len(pts) >= 1

    cp = client.get("/metrics/counterparties", params={"run_id": 1})
    assert cp.status_code == 200
    assert isinstance(cp.json(), list)


def test_post_run_missing_csv_400(tmp_path: Path) -> None:
    settings = Settings(
        database_path=tmp_path / "db.sqlite",
        internal_trades_path=tmp_path / "missing_i.csv",
        external_trades_path=tmp_path / "missing_e.csv",
        quarantine_dir=tmp_path / "q",
    )
    app = create_app(settings)
    client = TestClient(app)
    r = client.post("/runs/", json={})
    assert r.status_code == 400


def test_get_run_404(tmp_path: Path) -> None:
    app, _ = _app_with_data(tmp_path)
    client = TestClient(app)
    assert client.get("/runs/999").status_code == 404


def test_list_runs_pagination(tmp_path: Path) -> None:
    app, _ = _app_with_data(tmp_path)
    client = TestClient(app)
    for _ in range(3):
        client.post("/runs/", json={})
    r = client.get("/runs/", params={"limit": 2, "offset": 0})
    assert r.status_code == 200
    assert len(r.json()["items"]) == 2


def test_list_runs_second_page(tmp_path: Path) -> None:
    app, _ = _app_with_data(tmp_path)
    client = TestClient(app)
    for _ in range(3):
        client.post("/runs/", json={})
    r = client.get("/runs/", params={"limit": 2, "offset": 2})
    assert r.status_code == 200
    assert len(r.json()["items"]) == 1


def test_metrics_counterparties_404(tmp_path: Path) -> None:
    app, _ = _app_with_data(tmp_path)
    client = TestClient(app)
    assert client.get("/metrics/counterparties", params={"run_id": 999}).status_code == 404


def test_get_breaks_filter_unknown_type_empty(tmp_path: Path) -> None:
    app, _ = _app_with_data(tmp_path)
    client = TestClient(app)
    client.post("/runs/", json={})
    r = client.get(
        "/runs/1/breaks",
        params={"break_type": "__NONE_SUCH__", "limit": 50},
    )
    assert r.status_code == 200
    assert r.json()["total"] == 0
    assert r.json()["items"] == []


def test_get_breaks_limit_max_validation(tmp_path: Path) -> None:
    app, _ = _app_with_data(tmp_path)
    client = TestClient(app)
    client.post("/runs/", json={})
    assert (
        client.get("/runs/1/breaks", params={"limit": 501}).status_code == 422
    )


def test_post_run_invalid_as_of_422(tmp_path: Path) -> None:
    app, _ = _app_with_data(tmp_path)
    client = TestClient(app)
    r = client.post("/runs/", json={"as_of": "not-a-date"})
    assert r.status_code == 422


def test_post_run_returns_export_paths(tmp_path: Path) -> None:
    app, settings = _app_with_data(tmp_path)
    client = TestClient(app)
    pr = client.post("/runs/", json={})
    assert pr.status_code == 201
    body = pr.json()
    assert body["export_summary_csv"] is not None
    assert body["export_breaks_csv"] is not None
    assert Path(body["export_summary_csv"]).is_file()
    assert Path(body["export_breaks_csv"]).is_file()
    assert str(settings.exports_dir) in body["export_summary_csv"]


def test_post_run_export_disabled_null_paths(tmp_path: Path) -> None:
    app, _ = _app_with_data(tmp_path, export_handoff_enabled=False)
    client = TestClient(app)
    pr = client.post("/runs/", json={})
    assert pr.status_code == 201
    assert pr.json()["export_summary_csv"] is None
    assert pr.json()["export_breaks_csv"] is None


def test_post_export_run(tmp_path: Path) -> None:
    app, settings = _app_with_data(tmp_path)
    client = TestClient(app)
    client.post("/runs/", json={})
    r = client.post("/runs/1/export")
    assert r.status_code == 200
    data = r.json()
    assert data["run_id"] == 1
    assert Path(data["summary_csv"]).name == "run_1_summary.csv"


def test_post_export_run_not_found(tmp_path: Path) -> None:
    app, _ = _app_with_data(tmp_path)
    client = TestClient(app)
    assert client.post("/runs/99/export").status_code == 404


def test_post_export_disabled_400(tmp_path: Path) -> None:
    app, _ = _app_with_data(tmp_path, export_handoff_enabled=False)
    client = TestClient(app)
    client.post("/runs/", json={})
    assert client.post("/runs/1/export").status_code == 400
