"""Tests for A6 consent, account export, and account deletion."""

import pytest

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


@pytest.mark.explicit_consent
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
    # Deletion bumps token_version (A5), so the old token is rejected outright
    assert test_client.get("/api/auth/me", headers=headers).status_code == 401
    assert signin(test_client, "delete@test.com").status_code == 401


# --- Review follow-ups (A6) -------------------------------------------------

def _store(client):
    return client.app.state.data_store


def _seed_student_data(client, user_id, tag):
    store = _store(client)
    store.notes[f"note-{tag}"] = {"id": f"note-{tag}", "user_id": user_id, "title": tag, "content": tag}
    store.chats[f"chat-{tag}"] = {"id": f"chat-{tag}", "user_id": user_id, "messages": []}
    store.documents[f"doc-{tag}"] = {"id": f"doc-{tag}", "user_id": user_id, "filename": f"{tag}.pdf"}


def test_delete_removes_only_own_data_and_memberships(test_client):
    a = signup(test_client, "cascade-a@test.com").json()
    b = signup(test_client, "cascade-b@test.com").json()
    store = _store(test_client)
    _seed_student_data(test_client, a["user_id"], "a")
    _seed_student_data(test_client, b["user_id"], "b")
    store.classrooms["room-1"] = {
        "id": "room-1", "teacher_id": "teacher-x", "student_ids": [a["user_id"], b["user_id"]],
    }
    store.courses["course-1"] = {
        "id": "course-1", "owner_id": "teacher-x", "enrolled_student_ids": [a["user_id"], b["user_id"]],
    }

    exported = test_client.get("/api/auth/export", headers=auth_headers(signin(test_client, "cascade-a@test.com")))
    assert "note-b" not in exported.text and "chat-b" not in exported.text and "doc-b" not in exported.text

    headers = auth_headers(signin(test_client, "cascade-a@test.com"))
    assert test_client.post("/api/auth/delete", json={"password": PASSWORD}, headers=headers).status_code == 204

    assert "note-a" not in store.notes and "chat-a" not in store.chats and "doc-a" not in store.documents
    assert "note-b" in store.notes and "chat-b" in store.chats and "doc-b" in store.documents
    assert store.classrooms["room-1"]["student_ids"] == [b["user_id"]]
    assert store.courses["course-1"]["enrolled_student_ids"] == [b["user_id"]]


def test_teacher_with_courses_or_classrooms_cannot_delete_until_handed_over(test_client):
    teacher = signup(test_client, "owner-teacher@test.com").json()
    store = _store(test_client)
    store.classrooms["room-t"] = {"id": "room-t", "teacher_id": teacher["user_id"], "student_ids": []}

    headers = auth_headers(signin(test_client, "owner-teacher@test.com"))
    blocked = test_client.post("/api/auth/delete", json={"password": PASSWORD}, headers=headers)
    assert blocked.status_code == 400
    assert "classroom" in blocked.json()["detail"]
    assert store.users[teacher["user_id"]]["is_active"] is True

    del store.classrooms["room-t"]
    assert test_client.post("/api/auth/delete", json={"password": PASSWORD}, headers=headers).status_code == 204


@pytest.mark.explicit_consent
def test_admin_created_account_must_accept_consent_itself(test_client, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "ADMIN_EMAILS", "privacy-admin@test.com")
    signup(test_client, "privacy-admin@test.com")
    admin_headers = auth_headers(signin(test_client, "privacy-admin@test.com"))
    created = test_client.post(
        "/api/users",
        json={"email": "made-by-admin@test.com", "name": "Made", "role": "student"},
        headers=admin_headers,
    )
    assert created.status_code in (200, 201), created.text
    store = _store(test_client)
    user = next(u for u in store.users.values() if u["email"] == "made-by-admin@test.com")
    assert user["consent"] is False
    assert user["consent_source"] == "admin"
    assert user["consent_accepted_at"] is None

    from app.core.security import create_access_token
    token = create_access_token({"sub": user["id"], "email": user["email"], "role": "student"})
    headers = {"Authorization": f"Bearer {token}"}
    assert test_client.get("/api/auth/me", headers=headers).json()["consent_required"] is True
    accepted = test_client.post("/api/auth/consent", headers=headers)
    assert accepted.status_code == 200
    assert accepted.json()["consent_required"] is False
    assert user["consent_source"] == "user" and user["consent_accepted_at"]
