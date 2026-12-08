"""Exercise real classroom/assignment sources and private notification APIs."""

from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from importlib import import_module
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.db.init_db import InMemoryDataStore
from app.realtime.service import LiveQuizService


@pytest.fixture
def source_app(monkeypatch):
    # Even an accidental startup change must not load the shared Atlas URI.
    monkeypatch.setenv("MONGODB_URI", "")
    app = import_module("main").app
    store = InMemoryDataStore()
    created_at = datetime.now(timezone.utc).isoformat()
    roles = {"host": "teacher", "other-host": "teacher", "member": "student",
             "outside": "student", "inactive": "student", "admin": "admin"}
    store.users = {
        user_id: {"id": user_id, "full_name": user_id, "role": role,
                  "email": f"{user_id}@example.com", "is_active": user_id != "inactive",
                  "created_at": created_at}
        for user_id, role in roles.items()
    }

    @asynccontextmanager
    async def no_startup(_app):
        yield

    service = LiveQuizService()
    monkeypatch.setattr(app.router, "lifespan_context", no_startup)
    monkeypatch.setattr(app.state, "data_store", store, raising=False)
    monkeypatch.setattr(app.state, "live_quiz_service", service, raising=False)
    tokens = {user_id: create_access_token({"sub": user_id}) for user_id in roles}
    headers = {user_id: {"Authorization": f"Bearer {token}"} for user_id, token in tokens.items()}
    with TestClient(app) as client:
        yield SimpleNamespace(client=client, store=store, service=service, tokens=tokens, headers=headers)


def _history(test, user="member"):
    response = test.client.get("/api/live/notifications", headers=test.headers[user])
    assert response.status_code == 200, response.text
    return response.json()["notifications"]


def _authenticate(socket, token):
    socket.send_json({"type": "authenticate", "token": token})
    return socket.receive_json()


def _classroom(test):
    response = test.client.post(
        "/api/classrooms", headers=test.headers["host"],
        json={"name": "Notification source regression", "subject": "Computer Science"},
    )
    assert response.status_code == 201, response.text
    classroom = response.json()
    joined = test.client.post(
        "/api/classrooms/join", headers=test.headers["member"],
        json={"join_code": classroom["join_code"]},
    )
    assert joined.status_code == 200, joined.text
    return classroom


def _assignment(test, classroom):
    response = test.client.post(
        "/api/assignments", headers=test.headers["host"],
        data={"title": "Source event assignment", "description": "A private classroom task",
              "classroom_id": classroom["id"], "max_marks": "100",
              "deadline": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _submission(test, assignment):
    response = test.client.post(
        f"/api/assignments/{assignment['id']}/submission",
        headers=test.headers["member"], data={"text": "My private answer"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_real_assignment_and_grade_sources_deliver_privately_to_classroom_member(source_app):
    test = source_app
    classroom = _classroom(test)
    with test.client.websocket_connect("/ws/notifications") as stream:
        assert _authenticate(stream, test.tokens["member"]) == {"type": "notifications", "notifications": []}
        assignment = _assignment(test, classroom)
        assert [item["event"] for item in _history(test)] == ["assignment_created"]
        assert stream.receive_json()["notification"]["event"] == "assignment_created"
        assert _history(test, "outside") == []
        assert _history(test, "host") == []

        submission = _submission(test, assignment)
        response = test.client.patch(
            f"/api/assignments/{assignment['id']}/submissions/{submission['id']}/grade",
            headers=test.headers["host"], json={"marks": 87, "feedback": "Private grading feedback"},
        )
        assert response.status_code == 200, response.text
        history = _history(test)
        assert [item["event"] for item in history] == ["assignment_created", "marks_released"]
        notification = stream.receive_json()["notification"]
        assert notification["event"] == "marks_released"
        assert "marks" not in notification and "feedback" not in notification
        assert "87" not in notification["message"] and "Private grading" not in notification["message"]
        assert _history(test, "outside") == []
        assert _history(test, "other-host") == []


def test_failed_assignment_and_grade_mutations_do_not_emit_source_events(source_app):
    test = source_app
    classroom = _classroom(test)
    fields = {"title": "Forbidden assignment", "classroom_id": classroom["id"],
              "max_marks": "100", "deadline": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()}
    denied = test.client.post("/api/assignments", headers=test.headers["other-host"], data=fields)
    assert denied.status_code == 403
    assert _history(test) == []

    assignment = _assignment(test, classroom)
    submission = _submission(test, assignment)
    before = _history(test)
    path = f"/api/assignments/{assignment['id']}/submissions/{submission['id']}/grade"
    assert test.client.patch(path, headers=test.headers["other-host"], json={"marks": 50}).status_code == 403
    assert test.client.patch(path, headers=test.headers["host"], json={"marks": 101}).status_code == 400
    assert test.client.patch(path, headers=test.headers["host"], json={"marks": -1}).status_code == 422
    assert _history(test) == before
    assert _history(test, "outside") == []


@pytest.mark.parametrize("finish", ["end", "advance"])
def test_live_room_start_and_finish_are_real_private_notification_sources(source_app, quiz_payload, finish):
    test = source_app
    payload = {**quiz_payload, "questions": quiz_payload["questions"][:1]}
    response = test.client.post("/api/live/sessions", headers=test.headers["host"], json=payload)
    assert response.status_code == 201, response.text
    code = response.json()["room_code"]
    with test.client.websocket_connect(f"/ws/live/{code}") as room:
        assert _authenticate(room, test.tokens["member"])["session"]["participant_count"] == 1
        with test.client.websocket_connect("/ws/notifications") as stream:
            assert _authenticate(stream, test.tokens["member"]) == {"type": "notifications", "notifications": []}
            path = f"/api/live/sessions/{code}"
            started = test.client.post(f"{path}/advance", headers=test.headers["host"])
            assert started.status_code == 200, started.text
            assert [item["event"] for item in _history(test)] == ["quiz_published"]
            assert stream.receive_json()["notification"]["room_code"] == code
            active = room.receive_json()["session"]
            room.send_json({"type": "answer", "question_id": active["question"]["id"], "answer": 1})
            assert room.receive_json()["session"]["leaderboard"][0]["score"] == 1000
            assert room.receive_json()["type"] == "answer_accepted"
            ended = test.client.post(f"{path}/{finish}", headers=test.headers["host"])
            assert ended.status_code == 200 and ended.json()["status"] == "finished"
            assert room.receive_json()["session"]["status"] == "finished"
            assert [item["event"] for item in _history(test)] == ["quiz_published", "marks_released"]
            assert stream.receive_json()["notification"]["event"] == "marks_released"
            assert _history(test, "outside") == []
            assert test.client.post(f"{path}/end", headers=test.headers["host"]).status_code == 200
            assert len(_history(test)) == 2, "Ending an already finished room must not reannounce results"


def test_notification_history_and_dismissal_authentication_and_account_isolation(source_app):
    test = source_app
    shared = test.client.portal.call(
        test.service.notifications.publish, ["member", "outside"], "assignment_created",
        "Class update", "An assignment is available.",
    )
    newest = test.client.portal.call(
        test.service.notifications.publish, ["member"], "marks_released", "Marks ready", "Your result is available.",
    )
    assert test.client.get("/api/live/notifications").status_code == 401
    assert test.client.post("/api/live/notifications/dismiss", json={"notification_ids": [shared["id"]]}).status_code == 401
    for user in ("inactive", "admin"):
        assert test.client.get("/api/live/notifications", headers=test.headers[user]).status_code == 403
        assert test.client.post(
            "/api/live/notifications/dismiss", headers=test.headers[user], json={"notification_ids": [shared["id"]]},
        ).status_code == 403

    dismissed = test.client.post(
        "/api/live/notifications/dismiss", headers=test.headers["member"], json={"notification_ids": [shared["id"]]},
    )
    assert dismissed.status_code == 200
    assert dismissed.json()["notifications"] == [newest], "Clearing an older visible item must retain newer updates"
    assert _history(test, "outside") == [shared], "The same notification ID is private to each recipient's history"
    assert test.client.post(
        "/api/live/notifications/dismiss", headers=test.headers["outside"], json={"notification_ids": [newest["id"]]},
    ).json()["notifications"] == [shared]


@pytest.mark.parametrize("payload", [
    {}, {"notification_ids": None}, {"notification_ids": "all"},
    {"notification_ids": [123]}, {"notification_ids": [""]},
    {"notification_ids": [{"$ne": ""}]}, {"notification_ids": ["x" * 81]},
    {"notification_ids": [str(index) for index in range(51)]},
    {"notification_ids": [], "user_id": "outside"},
])
def test_dismissal_rejects_invalid_ids_and_client_selected_accounts(source_app, payload):
    response = source_app.client.post(
        "/api/live/notifications/dismiss", headers=source_app.headers["member"], json=payload,
    )
    assert response.status_code == 422
