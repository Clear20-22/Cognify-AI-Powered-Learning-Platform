"""
Integration tests for FastAPI endpoints using TestClient.
"""

def test_root_endpoint(test_client):
    response = test_client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Cognify AI Learning Platform"
    assert data["status"] == "active"


def test_health_check_endpoint(test_client):
    response = test_client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "ai_service" in data
    assert "database" in data
    assert "X-Process-Time" in response.headers
    assert "X-Request-ID" in response.headers
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["X-XSS-Protection"] == "1; mode=block"


def test_app_starts_and_reports_health_with_ai_keys(monkeypatch):
    """Startup and /health must work when AI providers are configured (CI has no keys)."""
    from fastapi.testclient import TestClient
    from main import app

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    ai = response.json()["ai_service"]
    assert ai["available"] is True
    assert ai["groq_enabled"] is True
