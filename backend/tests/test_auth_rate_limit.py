"""
Tests for A3: login lockout on every password check and per-IP auth limits.
Covers NFR-SEC-07 (lockout) and the A3 per-IP rate limits.
"""

import pytest
from app.core.config import get_settings
from app.core.security import SlidingWindowLimiter

PASSWORD = "SecurePass123"


def signup(client, email, password=PASSWORD):
    return client.post(
        "/api/auth/signup",
        json={"email": email, "password": password, "fullName": "Rate Test", "consent": True},
    )


def signin(client, email, password=PASSWORD):
    return client.post("/api/auth/signin", json={"email": email, "password": password})


@pytest.fixture
def low_limits(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "SIGNIN_FAILED_PER_IP", 3)
    monkeypatch.setattr(settings, "SIGNUP_PER_IP", 2)
    return settings


def test_failed_signins_from_one_ip_are_limited_across_accounts(test_client, low_limits):
    for i in range(3):
        signup(test_client, f"victim{i}@test.com")
    # One wrong password per account: no account reaches its own lockout,
    # but the IP reaches its limit.
    for i in range(3):
        assert signin(test_client, f"victim{i}@test.com", "WrongPass999").status_code == 401
    blocked = signin(test_client, "victim0@test.com", "WrongPass999")
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0
    # Even the right password is refused while the IP is blocked.
    assert signin(test_client, "victim0@test.com").status_code == 429


def test_successful_signins_do_not_count_towards_ip_limit(test_client, low_limits):
    """A whole class on one campus IP can sign in at once."""
    signup(test_client, "student@test.com")
    for _ in range(10):
        assert signin(test_client, "student@test.com").status_code == 200


def test_signups_from_one_ip_are_limited(test_client, low_limits):
    assert signup(test_client, "a@test.com").status_code == 200
    assert signup(test_client, "b@test.com").status_code == 200
    response = signup(test_client, "c@test.com")
    assert response.status_code == 429
    assert "Retry-After" in response.headers


def test_wrong_current_password_counts_towards_account_lockout(test_client):
    token = signup(test_client, "changer@test.com").json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    attempts = get_settings().LOGIN_MAX_FAILED_ATTEMPTS
    for _ in range(attempts):
        response = test_client.post(
            "/api/auth/change-password",
            json={"current_password": "WrongPass999", "new_password": "NewSecure456"},
            headers=headers,
        )
        assert response.status_code == 400
    locked = test_client.post(
        "/api/auth/change-password",
        json={"current_password": PASSWORD, "new_password": "NewSecure456"},
        headers=headers,
    )
    assert locked.status_code == 429
    # The same lockout protects sign-in.
    assert signin(test_client, "changer@test.com").status_code == 429


def test_sliding_window_limiter_expires_old_hits(monkeypatch):
    limiter = SlidingWindowLimiter()
    clock = [1000.0]
    monkeypatch.setattr("app.core.security.time.monotonic", lambda: clock[0])
    limiter.hit("k", 60)
    limiter.hit("k", 60)
    assert limiter.retry_after("k", 2, 60) is not None
    clock[0] += 61
    assert limiter.retry_after("k", 2, 60) is None
