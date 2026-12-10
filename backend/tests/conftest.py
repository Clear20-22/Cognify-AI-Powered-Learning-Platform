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
            json={"email": email, "password": "SecurePass123", "fullName": "Test User"},
        )
        assert res.status_code == 200, res.text
        data = res.json()
        return data["user_id"], {"Authorization": f"Bearer {data['access_token']}"}
    return _make


@pytest.fixture(autouse=True)
def default_signup_consent(request, monkeypatch):
    """A6 made `consent` required on /api/auth/signup.

    Bridge so other members' existing tests keep passing without editing their
    lines: a test sign-up that does not send `consent` gets `consent: True`.
    Tests that check consent itself use `@pytest.mark.explicit_consent`, and
    owners can switch to `signup_payload()` below whenever they like.
    """
    if request.node.get_closest_marker("explicit_consent"):
        return
    original_post = TestClient.post

    def post(self, url, *args, **kwargs):
        body = kwargs.get("json")
        if str(url).endswith("/api/auth/signup") and isinstance(body, dict) and "consent" not in body:
            kwargs["json"] = {**body, "consent": True}
        return original_post(self, url, *args, **kwargs)

    monkeypatch.setattr(TestClient, "post", post)


def signup_payload(email: str, password: str = "SecurePass123", **extra):
    """Sign-up body that includes the A6 consent field."""
    return {"email": email, "password": password, "fullName": "Test User", "consent": True, **extra}


def pytest_configure(config):
    config.addinivalue_line("markers", "explicit_consent: test sends its own consent value (A6)")
