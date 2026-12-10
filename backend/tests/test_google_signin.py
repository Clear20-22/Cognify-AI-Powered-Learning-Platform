"""Tests for A7 Google ID-token sign-in."""

import app.services.user_service as user_service_module

PASSWORD = "SecurePass123"


def test_google_signin_creates_account(test_client, monkeypatch):
    settings = user_service_module.get_settings()
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-google-client")

    monkeypatch.setattr(
        user_service_module,
        "google_id_token",
        type(
            "GoogleIdToken",
            (),
            {
                "verify_oauth2_token": staticmethod(
                    lambda credential, request, client_id: {
                        "sub": "google-user-123",
                        "email": "google@test.com",
                        "email_verified": True,
                        "name": "Google User",
                    }
                )
            },
        ),
    )
    monkeypatch.setattr(
        user_service_module,
        "google_requests",
        type("GoogleRequests", (), {"Request": lambda: object()}),
    )

    response = test_client.post(
        "/api/auth/google",
        json={"credential": "x" * 64},
    )
    assert response.status_code == 200
    assert response.json()["email"] == "google@test.com"
    assert response.json()["role"] == "student"
    assert response.json()["access_token"]


def test_google_signin_rejects_unverified_email(test_client, monkeypatch):
    settings = user_service_module.get_settings()
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-google-client")
    monkeypatch.setattr(
        user_service_module,
        "google_id_token",
        type(
            "GoogleIdToken",
            (),
            {
                "verify_oauth2_token": staticmethod(
                    lambda credential, request, client_id: {
                        "sub": "google-user-456",
                        "email": "unverified@test.com",
                        "email_verified": False,
                        "name": "Unverified User",
                    }
                )
            },
        ),
    )
    monkeypatch.setattr(
        user_service_module,
        "google_requests",
        type("GoogleRequests", (), {"Request": lambda: object()}),
    )

    response = test_client.post(
        "/api/auth/google",
        json={"credential": "x" * 64},
    )
    assert response.status_code == 401


def test_google_signin_links_existing_email_and_replaces_password(test_client, monkeypatch):
    signup = test_client.post(
        "/api/auth/signup",
        json={"email": "link@test.com", "password": PASSWORD, "fullName": "Link User"},
    )
    assert signup.status_code == 200

    settings = user_service_module.get_settings()
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-google-client")
    monkeypatch.setattr(
        user_service_module,
        "google_id_token",
        type(
            "GoogleIdToken",
            (),
            {
                "verify_oauth2_token": staticmethod(
                    lambda credential, request, client_id: {
                        "sub": "google-link-1",
                        "email": "link@test.com",
                        "email_verified": True,
                        "name": "Link User",
                    }
                )
            },
        ),
    )
    monkeypatch.setattr(
        user_service_module,
        "google_requests",
        type("GoogleRequests", (), {"Request": lambda: object()}),
    )

    linked = test_client.post("/api/auth/google", json={"credential": "x" * 64})
    assert linked.status_code == 200
    # A5 + A7: the linked account's token carries the bumped token_version,
    # and Google sign-in opens a refresh session too.
    linked_headers = {"Authorization": f"Bearer {linked.json()['access_token']}"}
    assert test_client.get("/api/auth/me", headers=linked_headers).status_code == 200
    assert user_service_module.get_settings().REFRESH_COOKIE_NAME in linked.cookies
    assert test_client.post("/api/auth/refresh").status_code == 200

    password_login = test_client.post(
        "/api/auth/signin",
        json={"email": "link@test.com", "password": PASSWORD},
    )
    assert password_login.status_code == 401


def test_google_signin_rejects_different_subject(test_client, monkeypatch):
    settings = user_service_module.get_settings()
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-google-client")

    def claims_for_subject(credential, request, client_id):
        subject = "google-subject-1" if credential.startswith("a") else "google-subject-2"
        return {
            "sub": subject,
            "email": "subject@test.com",
            "email_verified": True,
            "name": "Subject User",
        }

    monkeypatch.setattr(
        user_service_module,
        "google_id_token",
        type(
            "GoogleIdToken",
            (),
            {"verify_oauth2_token": staticmethod(claims_for_subject)},
        ),
    )
    monkeypatch.setattr(
        user_service_module,
        "google_requests",
        type("GoogleRequests", (), {"Request": lambda: object()}),
    )

    first = test_client.post("/api/auth/google", json={"credential": "a" * 64})
    assert first.status_code == 200
    second = test_client.post("/api/auth/google", json={"credential": "b" * 64})
    assert second.status_code == 401


def test_google_signin_missing_email_is_401(test_client, monkeypatch):
    settings = user_service_module.get_settings()
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-google-client")
    monkeypatch.setattr(
        user_service_module,
        "google_id_token",
        type(
            "GoogleIdToken",
            (),
            {
                "verify_oauth2_token": staticmethod(
                    lambda credential, request, client_id: {
                        "sub": "google-no-email",
                        "email_verified": True,
                    }
                )
            },
        ),
    )
    monkeypatch.setattr(
        user_service_module,
        "google_requests",
        type("GoogleRequests", (), {"Request": lambda: object()}),
    )

    response = test_client.post("/api/auth/google", json={"credential": "x" * 64})
    assert response.status_code == 401
