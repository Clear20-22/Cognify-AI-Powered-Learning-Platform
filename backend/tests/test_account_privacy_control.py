"""Tests for A6 consent, account export, and account deletion."""

PASSWORD = "SecurePass123"


def signup(client, email, consent=True):
    return client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": PASSWORD,
            "fullName": "Privacy User",
            "consent": consent,
        },
    )


def signin(client, email):
    return client.post(
        "/api/auth/signin",
        json={"email": email, "password": PASSWORD},
    )


def auth_headers(response):
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_signup_rejects_missing_consent(test_client):
    response = signup(test_client, "no-consent@test.com", consent=False)
    assert response.status_code == 422


def test_signup_requires_consent_field(test_client):
    response = test_client.post(
        "/api/auth/signup",
        json={"email": "omitted-consent@test.com", "password": PASSWORD, "fullName": "Consent User"},
    )
    assert response.status_code == 422


def test_account_export_returns_owned_data(test_client):
    signup(test_client, "export@test.com")
    response = signin(test_client, "export@test.com")
    exported = test_client.get("/api/auth/export", headers=auth_headers(response))
    assert exported.status_code == 200
    assert exported.headers["content-disposition"].startswith("attachment")
    data = exported.json()
    assert data["profile"]["email"] == "export@test.com"
    assert "notes" in data
    assert "chats" in data
    assert "exams" in data


def test_account_delete_requires_password_and_deactivates(test_client):
    signup(test_client, "delete@test.com")
    response = signin(test_client, "delete@test.com")
    headers = auth_headers(response)

    wrong = test_client.post(
        "/api/auth/delete",
        json={"password": "WrongPass999"},
        headers=headers,
    )
    assert wrong.status_code == 400

    deleted = test_client.post(
        "/api/auth/delete",
        json={"password": PASSWORD},
        headers=headers,
    )
    assert deleted.status_code == 204
    assert test_client.get("/api/auth/me", headers=headers).status_code == 403
    assert signin(test_client, "delete@test.com").status_code == 401
