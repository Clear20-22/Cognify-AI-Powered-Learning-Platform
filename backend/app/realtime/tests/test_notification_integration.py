"""Assignment notification source privacy and response-isolation regressions."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from app.realtime.integration import RealtimeNotificationMiddleware


class Store:
    def __init__(self, *, classroom=True):
        self.assignment = {"id": "asg-1", "teacher_id": "owner", "classroom_id": "class-1" if classroom else None}
        self.classroom = {"id": "class-1", "student_ids": ["member", "inactive", "owner", "member", "teacher-member"]}
        self.submission = {"id": "sub-1", "assignment_id": "asg-1", "student_id": "member", "status": "graded"}
        self.users = {
            "member": {"id": "member", "role": "student", "is_active": True,
                       "email": "member@example.test"},
            "other": {"id": "other", "role": "student", "is_active": True},
            "inactive": {"id": "inactive", "role": "student", "is_active": False},
            "owner": {"id": "owner", "role": "teacher", "is_active": True},
            "teacher-member": {"id": "teacher-member", "role": "teacher", "is_active": True},
            "admin": {"id": "admin", "role": "admin", "is_active": True},
            "legacy": {"id": "legacy", "is_active": True},
        }
        self.list_limit = None

    async def get_assignment(self, assignment_id):
        return self.assignment if self.assignment and self.assignment["id"] == assignment_id else None

    async def get_classroom(self, classroom_id):
        return self.classroom if self.classroom and self.classroom["id"] == classroom_id else None

    async def get_submission(self, submission_id):
        return self.submission if self.submission and self.submission["id"] == submission_id else None

    async def get_user(self, user_id):
        return self.users.get(user_id)

    async def list_users(self, limit=100):
        self.list_limit = limit
        return list(self.users.values())[:limit]


class Broker:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    async def publish(self, **notification):
        if self.fail:
            raise RuntimeError("private student grade and credential must not be logged")
        self.calls.append(notification)


class EmailService:
    def __init__(self):
        self.calls = []

    async def send(self, recipient, subject, body):
        self.calls.append((recipient, subject, body))


def _observe(store, payload, *, method="POST", path="/api/assignments", status=201,
             headers=None, chunks=None, broker=None, scope_type="http", email_service=None):
    broker = broker or Broker()
    email_service = email_service or EmailService()
    forwarded = []
    original = [{"type": "http.response.start", "status": status,
                 "headers": headers if headers is not None else [(b"content-type", b"application/json")]}]
    if chunks is None:
        chunks = [json.dumps(payload).encode()]
    original.extend({"type": "http.response.body", "body": chunk, "more_body": index < len(chunks) - 1}
                    for index, chunk in enumerate(chunks))
    factory_connections = []

    async def app(_scope, _receive, send):
        for message in original:
            assert broker.calls == [], "Publish only after the response has completed"
            await send(message)

    def factory(connection):
        factory_connections.append(connection)
        return SimpleNamespace(notifications=broker)

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        forwarded.append(message)

    application = SimpleNamespace(state=SimpleNamespace(data_store=store, email_service=email_service))
    scope = {"type": scope_type, "method": method, "path": path, "headers": [], "app": application}
    asyncio.run(RealtimeNotificationMiddleware(app, service_factory=factory)(scope, receive, send))
    assert forwarded == original, "The notification observer must preserve the source response exactly"
    return broker.calls, factory_connections


def test_classroom_assignment_notifies_only_current_active_members_from_saved_record():
    store = Store()
    calls, connections = _observe(store, {"id": "asg-1", "recipient_ids": ["other", "admin"], "classroom_id": "fake"})
    assert len(calls) == 1
    assert calls[0]["recipient_ids"] == ["member", "teacher-member"]
    assert calls[0]["event"] == "assignment_created"
    assert connections[0].app.state.data_store is store


def test_legacy_assignment_notifies_active_students_including_legacy_role_only():
    store = Store(classroom=False)
    calls, _ = _observe(store, {"id": "asg-1"})
    assert calls[0]["recipient_ids"] == ["member", "other", "legacy"]
    assert store.list_limit == 100000


def test_classroom_recipients_are_deduplicated_and_published_in_bounded_batches():
    store = Store()
    store.users = {f"student-{index}": {"id": f"student-{index}", "role": "student"} for index in range(501)}
    store.classroom["student_ids"] = list(store.users) + ["student-0", "missing", None, ""]
    calls, _ = _observe(store, {"id": "asg-1"})
    assert [len(call["recipient_ids"]) for call in calls] == [500, 1]
    assert len({item for call in calls for item in call["recipient_ids"]}) == 501


def test_grade_notification_targets_saved_submission_owner_without_marks_or_feedback():
    store = Store()
    email_service = EmailService()
    calls, _ = _observe(
        store, {"id": "sub-1", "assignment_id": "asg-1", "student_id": "other",
                "status": "graded", "marks": 93, "feedback": "private feedback"},
        method="PATCH", path="/api/assignments/asg-1/submissions/sub-1/grade", status=200,
        email_service=email_service,
    )
    assert len(calls) == 1
    assert calls[0]["recipient_ids"] == ["member"]
    assert calls[0]["event"] == "marks_released"
    encoded = json.dumps(calls)
    assert "93" not in encoded and "private feedback" not in encoded and "other" not in encoded
    assert len(email_service.calls) == 1
    assert email_service.calls[0][0:2] == ("member@example.test", "Your assignment has been graded")
    assert "93" not in email_service.calls[0][2] and "private feedback" not in email_service.calls[0][2]


def test_valid_maximum_unicode_answer_and_feedback_still_produce_grade_notification():
    payload = {"id": "sub-1", "assignment_id": "asg-1", "status": "graded",
               "text": "\U0001f4da" * 20000, "feedback": "\u09ad" * 5000}
    encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    assert len(encoded) > 64 * 1024
    calls, _ = _observe(
        Store(), None, method="PATCH", path="/api/assignments/asg-1/submissions/sub-1/grade",
        status=200, chunks=[encoded[:50000], encoded[50000:]],
    )
    assert calls[0]["recipient_ids"] == ["member"]
    assert calls[0]["event"] == "marks_released"
    assert "text" not in calls[0] and "feedback" not in calls[0]


@pytest.mark.parametrize("change", ["missing-assignment", "missing-classroom", "removed", "inactive"])
def test_grades_are_not_announced_after_access_is_removed(change):
    store = Store()
    if change == "missing-assignment":
        store.assignment = None
    elif change == "missing-classroom":
        store.classroom = None
    elif change == "removed":
        store.classroom["student_ids"].remove("member")
        store.classroom["student_ids"].remove("member")
    else:
        store.users["member"]["is_active"] = False
    calls, _ = _observe(
        store, {"id": "sub-1", "assignment_id": "asg-1", "status": "graded"},
        method="PATCH", path="/api/assignments/asg-1/submissions/sub-1/grade", status=200,
    )
    assert calls == []


@pytest.mark.parametrize("payload", [
    {"id": "wrong", "assignment_id": "asg-1", "status": "graded"},
    {"id": "sub-1", "assignment_id": "wrong", "status": "graded"},
    {"id": "sub-1", "assignment_id": "asg-1", "status": "submitted"},
])
def test_grade_response_must_match_saved_resource_and_success_state(payload):
    calls, _ = _observe(
        Store(), payload, method="PATCH", path="/api/assignments/asg-1/submissions/sub-1/grade", status=200,
    )
    assert calls == []


def test_streamed_response_is_observed_only_after_all_chunks_complete():
    calls, _ = _observe(Store(), None, chunks=[b'{"id":', b'"asg-1"}'])
    assert len(calls) == 1


@pytest.mark.parametrize("options", [
    {"status": 403}, {"status": 500}, {"method": "GET"},
    {"path": "/api/assignments/asg-1"}, {"path": "/unrelated"},
    {"headers": [(b"content-type", b"text/plain")]},
    {"chunks": [b"not json"]}, {"chunks": [b"[1,2]"]},
    {"chunks": [b'{"id":"asg-1","padding":"' + b"x" * (256 * 1024) + b'"}']},
    {"scope_type": "websocket"},
])
def test_failed_unrelated_or_invalid_responses_cannot_publish(options):
    calls, connections = _observe(Store(), {"id": "asg-1"}, **options)
    assert calls == [] and connections == []


def test_notification_failure_preserves_assignment_response_and_logs_no_private_detail(caplog):
    calls, _ = _observe(Store(), {"id": "asg-1"}, broker=Broker(fail=True))
    assert calls == []
    assert "RuntimeError" in caplog.text
    assert "credential" not in caplog.text and "student grade" not in caplog.text


def test_nonexistent_saved_assignment_cannot_trigger_client_selected_notifications():
    calls, _ = _observe(Store(), {"id": "asg-other", "recipient_ids": ["member"]})
    assert calls == []
