import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

import app.analytics as analytics_module
from app.analytics import ProductAnalytics, ProductAnalyticsMiddleware


class _FakeAnalytics:
    def __init__(self):
        self.events = []

    async def capture(self, event, user_id, properties=None):
        self.events.append((event, user_id, properties))

    def hash_topic(self, topic):
        return "a" * 64


def test_posthog_capture_uses_hmac_ids_and_only_allowlisted_properties(monkeypatch):
    monkeypatch.setenv("ANALYTICS_ENABLED", "true")
    monkeypatch.setenv("POSTHOG_PROJECT_API_KEY", "project-write-key")
    monkeypatch.setenv("POSTHOG_HOST", "https://eu.i.posthog.com")
    monkeypatch.setenv("ANALYTICS_ID_HASH_KEY", "stable-private-hash-key-with-32-plus-characters")
    analytics = ProductAnalytics()
    captured = {}

    class _Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

    def fake_urlopen(request, timeout):
        captured["payload"] = json.loads(request.data)
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        return _Response()

    monkeypatch.setattr(analytics_module, "urlopen", fake_urlopen)
    topic_key = analytics.hash_topic("Algebra")
    sent = asyncio.run(analytics.capture(
        "practice_test_completed",
        "user-private-id",
        {"topic_key": topic_key, "score_percent": 82.5, "attempt_number": 2, "email": "private@test"},
    ))

    payload = captured["payload"]
    assert sent is True
    assert captured["url"] == "https://eu.i.posthog.com/capture/"
    assert captured["timeout"] == 3
    assert payload["distinct_id"] == analytics.hash_user_id("user-private-id")
    assert "user-private-id" not in json.dumps(payload)
    assert "private@test" not in json.dumps(payload)
    assert payload["properties"] == {
        "$geoip_disable": True,
        "$process_person_profile": False,
        "topic_key": topic_key,
        "score_percent": 82.5,
        "attempt_number": 2,
    }


def test_analytics_is_disabled_without_explicit_opt_in(monkeypatch):
    monkeypatch.delenv("ANALYTICS_ENABLED", raising=False)
    monkeypatch.setenv("POSTHOG_PROJECT_API_KEY", "project-write-key")
    monkeypatch.setenv("ANALYTICS_ID_HASH_KEY", "stable-private-hash-key-with-32-plus-characters")
    analytics = ProductAnalytics()

    assert asyncio.run(analytics.capture("student_active", "student-1")) is False


def test_posthog_failure_does_not_change_successful_response(monkeypatch, caplog):
    monkeypatch.setenv("ANALYTICS_ENABLED", "true")
    monkeypatch.setenv("POSTHOG_PROJECT_API_KEY", "project-write-key")
    monkeypatch.setenv("ANALYTICS_ID_HASH_KEY", "stable-private-hash-key-with-32-plus-characters")

    def fail_urlopen(*_args, **_kwargs):
        raise OSError("private network response")

    monkeypatch.setattr(analytics_module, "urlopen", fail_urlopen)
    app = FastAPI()
    app.add_middleware(ProductAnalyticsMiddleware, analytics=ProductAnalytics())

    @app.post("/api/auth/signup")
    async def signup():
        return {"user_id": "student-1", "role": "student", "email": "private@test"}

    with TestClient(app) as client:
        response = client.post("/api/auth/signup")

    assert response.status_code == 200
    assert "OSError" in caplog.text
    assert "private network response" not in caplog.text
    assert "private@test" not in caplog.text


def test_middleware_tracks_signup_login_and_completed_practice_tests_without_pii(monkeypatch):
    monkeypatch.setattr(analytics_module, "decode_access_token", lambda token: {"sub": "student-1"})
    tracker = _FakeAnalytics()
    app = FastAPI()
    app.add_middleware(ProductAnalyticsMiddleware, analytics=tracker)
    app.state.data_store = SimpleNamespace(
        get_exam=_completed_exam,
        get_user_exams=_user_exams,
        get_user=_student_user,
    )

    @app.post("/api/auth/signup")
    async def signup():
        return {"user_id": "student-1", "role": "student", "email": "private@test", "access_token": "secret"}

    @app.post("/api/auth/signin")
    async def signin():
        return {"user_id": "student-1", "role": "student", "email": "private@test", "access_token": "secret"}

    @app.get("/api/auth/me")
    async def current_user():
        return {"user_id": "student-1", "role": "student"}

    @app.post("/api/exams/submit")
    async def submit_exam(request: Request):
        payload = await request.json()
        return {"exam_id": payload["exam_id"], "score": 87.5}

    async def get_exam(exam_id):
        return await _completed_exam(exam_id)

    async def get_user_exams(user_id):
        return await _user_exams(user_id)

    app.state.data_store.get_exam = get_exam
    app.state.data_store.get_user_exams = get_user_exams

    with TestClient(app) as client:
        client.post("/api/auth/signup")
        client.post("/api/auth/signin")
        client.get("/api/auth/me", headers={"Authorization": "Bearer valid-token"})
        client.post("/api/exams/submit", json={"exam_id": "exam-2", "answers": {}})

    assert [event[0] for event in tracker.events] == [
        "student_signed_up", "student_active", "student_active", "practice_test_completed",
    ]
    assert tracker.events[3][1] == "student-1"
    assert tracker.events[3][2] == {
        "topic_key": "a" * 64,
        "score_percent": 87.5,
        "attempt_number": 2,
    }


async def _completed_exam(exam_id):
    assert exam_id == "exam-2"
    return {
        "id": "exam-2",
        "user_id": "student-1",
        "topic": "Algebra",
        "submitted": True,
        "status": "completed",
        "score": 87.5,
    }


async def _user_exams(user_id):
    assert user_id == "student-1"
    return [
        {"topic": "algebra", "submitted": True, "status": "completed"},
        {"topic": "Algebra", "submitted": True, "status": "completed"},
    ]


def test_teacher_dashboard_event_uses_authenticated_teacher_only(monkeypatch):
    tracker = _FakeAnalytics()
    monkeypatch.setattr(analytics_module, "decode_access_token", lambda token: {"sub": "teacher-1"})
    app = FastAPI()
    app.add_middleware(ProductAnalyticsMiddleware, analytics=tracker)
    app.state.data_store = SimpleNamespace(
        get_user=lambda user_id: _teacher_user(user_id),
    )

    @app.get("/api/assignments/dashboard")
    async def dashboard():
        return {"summary": []}

    with TestClient(app) as client:
        response = client.get(
            "/api/assignments/dashboard",
            headers={"Authorization": "Bearer valid-token"},
        )

    assert response.status_code == 200
    assert tracker.events == [("teacher_dashboard_opened", "teacher-1", None)]


async def _teacher_user(user_id):
    assert user_id == "teacher-1"
    return {"id": user_id, "role": "teacher", "is_active": True}


async def _student_user(user_id):
    assert user_id == "student-1"
    return {"id": user_id, "role": "student", "is_active": True}
