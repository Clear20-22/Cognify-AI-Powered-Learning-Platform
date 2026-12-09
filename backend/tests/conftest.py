"""
Pytest Fixtures for Cognify Backend
"""

import sys
import os
import pytest
from fastapi.testclient import TestClient

# Add backend directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Tests must never touch a real database: an empty MONGODB_URI makes the app
# fall back to the in-memory store. Set before importing main so load_dotenv()
# (which does not override existing variables) cannot load the real URI.
os.environ["MONGODB_URI"] = ""
# Same for AI keys: tests must never call a real provider (slow, costs quota).
os.environ["GROQ_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""

from main import app
from app.db.init_db import InMemoryDataStore
from app.services.ai_providers import MockProvider, AIProviderChain


@pytest.fixture
def test_client():
    """FastAPI TestClient fixture."""
    with TestClient(app) as client:
        yield client


@pytest.fixture
def in_memory_store():
    """Fresh InMemoryDataStore instance for tests."""
    return InMemoryDataStore()


@pytest.fixture
def mock_ai_chain():
    """AIProviderChain initialized with MockProvider."""
    return AIProviderChain([MockProvider()])


@pytest.fixture(autouse=True)
def reset_auth_rate_limiter():
    """Per-IP auth limits (A3) are process-wide; start every test with clean counts."""
    from app.core.security import auth_rate_limiter
    auth_rate_limiter.reset()
    yield
    auth_rate_limiter.reset()


@pytest.fixture(autouse=True)
def teacher_signup_without_approval(monkeypatch):
    """
    Most tests sign up teachers directly. Teacher approval (A4) is switched off
    here; tests in test_teacher_approval.py switch it back on.
    """
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "TEACHER_SIGNUP_REQUIRES_APPROVAL", False)


@pytest.fixture(autouse=True)
def reset_ai_rate_limiter():
    """Per-user AI rate limits (FR-AI-10) are process-wide; reset between tests."""
    from app.services.ai_service import ai_rate_limiter
    ai_rate_limiter.reset()
    yield
    ai_rate_limiter.reset()


@pytest.fixture
def make_user(test_client):
    """Sign up a student; returns (user_id, auth headers). Chat and other routes need a token."""
    def _make(email: str):
        res = test_client.post(
            "/api/auth/signup",
            json={"email": email, "password": "SecurePass123", "fullName": "Test User", "consent": True},
        )
        assert res.status_code == 200, res.text
        data = res.json()
        return data["user_id"], {"Authorization": f"Bearer {data['access_token']}"}
    return _make
