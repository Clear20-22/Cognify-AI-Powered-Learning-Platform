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
