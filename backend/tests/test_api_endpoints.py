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


def test_health_reports_configured_model_names(monkeypatch):
    """S3: /health must show the models in settings, not stale hard-coded names."""
    from fastapi.testclient import TestClient
    from main import app

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    with TestClient(app) as client:
        data = client.get("/health").json()["ai_service"]
    from app.core.config import get_settings
    s = get_settings()
    assert f"Groq ({s.AI_MODEL_GROQ})" in data["available_providers"]
    assert f"Gemini ({s.AI_MODEL_GEMINI})" in data["available_providers"]
    assert data["groq_enabled"] and data["gemini_enabled"]
    assert not any("llama-3.3" in p or "2.0-flash-exp" in p for p in data["available_providers"])
