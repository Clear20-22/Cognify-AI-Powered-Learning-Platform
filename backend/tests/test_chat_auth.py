"""Issue #11: chat endpoints need sign-in, use the token's user, and keep chats private."""

import pytest


def _chat(client, headers, **body):
    return client.post("/api/chats", json={"topic": "Algebra", "difficulty": "easy", **body}, headers=headers)


def test_every_chat_route_requires_a_token(test_client):
    assert test_client.post("/api/chat", json={"message": "hi"}).status_code == 401
    assert test_client.post(
        "/api/chats", json={"user_id": "x", "topic": "T", "difficulty": "easy"}).status_code == 401
    assert test_client.get("/api/chats/some-chat").status_code == 401
    assert test_client.get("/api/users/someone/chats").status_code == 401


def test_cannot_create_a_chat_in_someone_elses_name(test_client, make_user):
    victim_id, _ = make_user("victim1@example.com")
    _, attacker = make_user("attacker1@example.com")
    res = _chat(test_client, attacker, user_id=victim_id)
    assert res.status_code == 403


def test_cannot_send_a_message_as_someone_else(test_client, make_user):
    victim_id, _ = make_user("victim2@example.com")
    _, attacker = make_user("attacker2@example.com")
    res = test_client.post("/api/chat", json={"message": "hello", "user_id": victim_id}, headers=attacker)
    assert res.status_code == 403


def test_cannot_list_or_read_another_users_chats(test_client, make_user):
    victim_id, victim = make_user("victim3@example.com")
    _, attacker = make_user("attacker3@example.com")
    chat_id = _chat(test_client, victim, user_id=victim_id).json()["chat_id"]

    assert test_client.get(f"/api/users/{victim_id}/chats", headers=attacker).status_code == 403
    assert test_client.get(f"/api/chats/{chat_id}", headers=attacker).status_code == 403
    # the owner still can
    assert test_client.get(f"/api/users/{victim_id}/chats", headers=victim).status_code == 200
    assert test_client.get(f"/api/chats/{chat_id}", headers=victim).status_code == 200


def test_cannot_write_into_someone_elses_chat(test_client, make_user):
    victim_id, victim = make_user("victim4@example.com")
    _, attacker = make_user("attacker4@example.com")
    chat_id = _chat(test_client, victim, user_id=victim_id).json()["chat_id"]
    before = len(test_client.get(f"/api/chats/{chat_id}", headers=victim).json()["messages"])

    res = test_client.post("/api/chat", json={"message": "injected", "chat_id": chat_id}, headers=attacker)
    assert res.status_code == 403
    after = len(test_client.get(f"/api/chats/{chat_id}", headers=victim).json()["messages"])
    assert after == before


def test_user_comes_from_the_token_when_body_has_no_user_id(test_client, make_user):
    uid, headers = make_user("owner5@example.com")
    res = test_client.post("/api/chat", json={"message": "Explain limits"}, headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["user_id"] == uid and body["chat_id"]
    # the saved conversation is listed for that user
    chats = test_client.get(f"/api/users/{uid}/chats", headers=headers).json()
    assert chats["total"] == 1


def test_own_user_id_in_body_is_still_accepted(test_client, make_user):
    uid, headers = make_user("owner6@example.com")
    res = test_client.post("/api/chat", json={"message": "hi there", "user_id": uid}, headers=headers)
    assert res.status_code == 200
