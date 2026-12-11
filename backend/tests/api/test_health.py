"""Health endpoint contract (document 2, section 2.11; TC-N06 precursor)."""

from fastapi.testclient import TestClient

from app.main import create_app


def test_health_endpoint_reports_ok_when_database_is_reachable() -> None:
    app = create_app(db_health_check=lambda: True)
    client = TestClient(app)

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_endpoint_returns_503_when_database_is_unavailable() -> None:
    app = create_app(db_health_check=lambda: False)
    client = TestClient(app)

    response = client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}
