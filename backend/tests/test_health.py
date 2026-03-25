"""Milestone 0: API health endpoint."""

from fastapi.testclient import TestClient

from reconbot.main import create_app


def test_health_returns_ok() -> None:
    app = create_app()
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database_ok"] is True
    assert body["database_path"].endswith("recon_history.db")
