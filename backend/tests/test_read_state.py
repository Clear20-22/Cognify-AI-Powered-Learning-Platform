"""Unread-badge read state on the server (MIM — M5, W19)."""

from uuid import uuid4

PASSWORD = "SecurePass123"


def signup(client):
    email = f"reader-{uuid4().hex[:8]}@readstate.com"
    response = client.post("/api/auth/signup", json={
        "email": email, "password": PASSWORD, "fullName": "Reader", "role": "student",
    })
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_requires_sign_in(test_client):
    assert test_client.get("/api/read-state").status_code in (401, 403)


def test_new_user_starts_empty(test_client):
    me = signup(test_client)
    response = test_client.get("/api/read-state", headers=me)
    assert response.status_code == 200
    assert response.json() == {"chats": {}, "announcements": []}


def test_chat_unread_count_and_clear(test_client):
    me = signup(test_client)
    test_client.post("/api/read-state/chats/c1/unread", headers=me)
    response = test_client.post("/api/read-state/chats/c1/unread", headers=me)
    assert response.json()["chats"] == {"c1": 2}

    response = test_client.delete("/api/read-state/chats/c1", headers=me)
    assert response.status_code == 200
    assert response.json()["chats"] == {}
    # Clearing an unknown chat is harmless.
    assert test_client.delete("/api/read-state/chats/nope", headers=me).status_code == 200


def test_announcements_seen_are_kept_once(test_client):
    me = signup(test_client)
    test_client.post("/api/read-state/announcements/seen", json={"ids": ["a1", "a2"]}, headers=me)
    response = test_client.post(
        "/api/read-state/announcements/seen", json={"ids": ["a2", "a3", "a3"]}, headers=me
    )
    assert response.json()["announcements"] == ["a1", "a2", "a3"]
    # The state survives: another request (another device) sees it.
    assert test_client.get("/api/read-state", headers=me).json()["announcements"] == ["a1", "a2", "a3"]


def test_state_is_per_user(test_client):
    alice, bob = signup(test_client), signup(test_client)
    test_client.post("/api/read-state/chats/c1/unread", headers=alice)
    assert test_client.get("/api/read-state", headers=bob).json() == {"chats": {}, "announcements": []}


def test_merge_uploads_old_browser_state(test_client):
    me = signup(test_client)
    test_client.post("/api/read-state/chats/c1/unread", headers=me)
    response = test_client.post("/api/read-state/merge", json={
        "chats": {"c1": 3, "c2": 1, "c3": 0}, "announcements": ["a1", "a1"],
    }, headers=me)
    assert response.status_code == 200
    assert response.json() == {"chats": {"c1": 3, "c2": 1}, "announcements": ["a1"]}


def test_seen_list_is_capped(test_client, monkeypatch):
    from app.services import read_state_service
    monkeypatch.setattr(read_state_service, "MAX_SEEN_ANNOUNCEMENTS", 3)
    me = signup(test_client)
    response = test_client.post(
        "/api/read-state/announcements/seen", json={"ids": ["a1", "a2", "a3", "a4"]}, headers=me
    )
    assert response.json()["announcements"] == ["a2", "a3", "a4"]


def test_rejects_too_long_id(test_client):
    me = signup(test_client)
    response = test_client.post(
        "/api/read-state/announcements/seen", json={"ids": ["x" * 200]}, headers=me
    )
    assert response.status_code == 400
