"""Health endpoint contract (document 2, section 2.11; document 4, TC-N06 precursor)."""

from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint_reports_ok() -> None:
    client = TestClient(app)

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
