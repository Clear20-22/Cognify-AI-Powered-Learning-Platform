"""Tests for A1 password reset and signup email verification."""

import re
import pytest
from app.services.user_service import UserService

PASSWORD = "SecurePass123"


@pytest.fixture
def sent_emails(monkeypatch):
    sent = []

    async def capture(self, recipient, subject, body):
        sent.append({"recipient": recipient, "subject": subject, "body": body})

    monkeypatch.setattr(UserService, "_send_email", capture)
    return sent


def token_from_email(sent_email):
    match = re.search(r"[?&]token=([A-Za-z0-Z_-]+)", sent_email["body"])
    assert match
    return match.group(1)


def test_signup_issues_verification_email(test_client, sent_emails):
    response = test_client.post(
        "/api/auth/signup",
        json={"email": "verify@test.com", "password": PASSWORD, "fullName": "Verify User", "consent": True},
    )
    assert response.status_code == 200
    assert len(sent_emails) == 1
    assert sent_emails[0]["recipient"] == "verify@test.com"
    assert "Verify" in sent_emails[0]["subject"]


def test_email_verification_token_verifies_account(test_client, sent_emails):
    test_client.post(
        "/api/auth/signup",
        json={"email": "verified@test.com", "password": PASSWORD, "fullName": "Verified User", "consent": True},
    )
    token = token_from_email(sent_emails[0])

    response = test_client.post(
        "/api/auth/email-verification/confirm",
        json={"token": token},
    )
    assert response.status_code == 200
    assert response.json()["message"] == "Email verified successfully."

    replay = test_client.post(
        "/api/auth/email-verification/confirm",
        json={"token": token},
    )
    assert replay.status_code == 400


def test_password_reset_request_does_not_reveal_unknown_email(test_client, sent_emails):
    unknown = test_client.post(
        "/api/auth/password-reset/request",
        json={"email": "unknown@test.com"},
    )
    known = test_client.post(
        "/api/auth/password-reset/request",
        json={"email": "no-such-user@test.com"},
    )
    assert unknown.status_code == known.status_code == 200
    assert unknown.json()["message"] == known.json()["message"]


def test_password_reset_changes_password(test_client, sent_emails):
    test_client.post(
        "/api/auth/signup",
        json={"email": "reset@test.com", "password": PASSWORD, "fullName": "Reset User", "consent": True},
    )
    test_client.post(
        "/api/auth/password-reset/request",
        json={"email": "reset@test.com"},
    )

    reset_email = next(email for email in sent_emails if "Reset" in email["subject"])
    token = token_from_email(reset_email)
    response = test_client.post(
        "/api/auth/password-reset/confirm",
        json={"token": token, "new_password": "NewSecure456"},
    )
    assert response.status_code == 200

    old = test_client.post(
        "/api/auth/signin",
        json={"email": "reset@test.com", "password": PASSWORD},
    )
    new = test_client.post(
        "/api/auth/signin",
        json={"email": "reset@test.com", "password": "NewSecure456"},
    )
    assert old.status_code == 401
    assert new.status_code == 200

    replay = test_client.post(
        "/api/auth/password-reset/confirm",
        json={"token": token, "new_password": "AnotherSecure789"},
    )
    assert replay.status_code == 400


def test_new_email_action_routes_are_rate_limited(test_client, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "AUTH_RATE_LIMIT_WINDOW_MINUTES", 10)
    for _ in range(5):
        response = test_client.post(
            "/api/auth/password-reset/request",
            json={"email": "rate-limit@test.com"},
        )
        assert response.status_code == 200
    blocked = test_client.post(
        "/api/auth/password-reset/request",
        json={"email": "rate-limit@test.com"},
    )
    assert blocked.status_code == 429


def test_password_reset_ends_existing_sessions(test_client, sent_emails):
    signup = test_client.post(
        "/api/auth/signup",
        json={"email": "reset-sessions@test.com", "password": PASSWORD, "fullName": "Reset User"},
    )
    old_token = signup.json()["access_token"]
    test_client.post("/api/auth/password-reset/request", json={"email": "reset-sessions@test.com"})
    reset_email = next(email for email in sent_emails if "Reset" in email["subject"])
    test_client.post(
        "/api/auth/password-reset/confirm",
        json={"token": token_from_email(reset_email), "new_password": "NewSecure456"},
    )
    me = test_client.get("/api/auth/me", headers={"Authorization": f"Bearer {old_token}"})
    assert me.status_code == 401
