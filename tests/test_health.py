from fastapi.testclient import TestClient

from app.main import create_app


def test_health_endpoint_returns_non_html_readiness_payload(tmp_path):
    app = create_app(tmp_path / "health.db", seed_requests=False)

    response = TestClient(app).get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "application/json" in response.headers["content-type"]
