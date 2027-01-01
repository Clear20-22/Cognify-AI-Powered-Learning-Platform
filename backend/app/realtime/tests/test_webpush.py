import asyncio
import base64
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.deps import get_current_active_user
from app.api.v1.live import router as live_router
from app.realtime.service import LiveQuizService
from app.realtime.webpush import (
    PushSubscriptionError,
    PushSubscriptionRequest,
    WebPushConfig,
    WebPushService,
)


class _Cursor:
    def __init__(self, records):
        self.records = records

    async def to_list(self, length):
        return self.records[:length]


class _Collection:
    def __init__(self):
        self.records = {}

    async def create_index(self, *args, **kwargs):
        pass

    async def find_one(self, query, projection=None):
        return self.records.get(query["_id"])

    async def count_documents(self, query):
        return sum(record["user_id"] == query["user_id"] for record in self.records.values())

    async def update_one(self, query, update, upsert=False):
        endpoint_id = query["_id"]
        record = self.records.get(endpoint_id)
        if record and record["user_id"] != query["user_id"]:
            from pymongo.errors import DuplicateKeyError
            raise DuplicateKeyError("duplicate subscription id")
        self.records[endpoint_id] = {
            **(record or update.get("$setOnInsert", {})),
            **update["$set"],
            "_id": endpoint_id,
        }

    async def delete_one(self, query):
        record = self.records.get(query["_id"])
        if record and ("user_id" not in query or record["user_id"] == query["user_id"]):
            self.records.pop(query["_id"])
            return SimpleNamespace(deleted_count=1)
        return SimpleNamespace(deleted_count=0)

    def find(self, query):
        user_ids = set(query["user_id"]["$in"])
        return _Cursor([record for record in self.records.values() if record["user_id"] in user_ids])


class _Database:
    def __init__(self):
        self.collection = _Collection()

    def __getitem__(self, name):
        assert name == "web_push_subscriptions"
        return self.collection


def _subscription(endpoint="https://fcm.googleapis.com/fcm/send/sub-1"):
    public_key = base64.urlsafe_b64encode(b"\x04" + b"k" * 64).decode().rstrip("=")
    auth = base64.urlsafe_b64encode(b"a" * 16).decode().rstrip("=")
    return {"endpoint": endpoint, "keys": {"p256dh": public_key, "auth": auth}}


def _service(database=None):
    return WebPushService(
        database or _Database(),
        WebPushConfig(
            _subscription()["keys"]["p256dh"], "private.pem", "mailto:admin@example.test"
        ),
    )


@pytest.mark.parametrize("endpoint", [
    "http://fcm.googleapis.com/fcm/send/sub-1",
    "https://127.0.0.1/fcm/send/sub-1",
    "https://localhost/fcm/send/sub-1",
    "https://fcm.googleapis.com.attacker.test/fcm/send/sub-1",
    "https://user@fcm.googleapis.com/fcm/send/sub-1",
    "https://fcm.googleapis.com:444/fcm/send/sub-1",
])
def test_subscription_rejects_non_https_and_untrusted_push_endpoints(endpoint):
    payload = _subscription(endpoint)
    with pytest.raises(ValidationError):
        PushSubscriptionRequest.model_validate(payload)


def test_subscription_is_private_per_user_and_can_be_removed():
    database = _Database()
    service = _service(database)
    payload = _subscription()

    asyncio.run(service.subscribe("student-1", payload))
    asyncio.run(service.subscribe("student-1", payload))
    assert len(database.collection.records) == 1
    with pytest.raises(PushSubscriptionError) as error:
        asyncio.run(service.subscribe("student-2", payload))
    assert error.value.status_code == 409
    assert asyncio.run(service.unsubscribe("student-2", payload["endpoint"])) is False
    assert asyncio.run(service.unsubscribe("student-1", payload["endpoint"])) is True
    assert database.collection.records == {}


def test_push_delivery_removes_expired_endpoints_and_contains_only_generic_data():
    database = _Database()
    service = _service(database)
    payload = _subscription()
    asyncio.run(service.subscribe("student-1", payload))
    stale_payload = _subscription("https://updates.push.services.mozilla.com/wpush/v2/stale")
    asyncio.run(service.subscribe("student-1", stale_payload))
    sent = []

    def send(record, body):
        if "stale" in record["endpoint"]:
            raise RuntimeError("expired")
        sent.append((record, body))

    def send_with_expiration(record, body):
        if "stale" in record["endpoint"]:
            error = RuntimeError("expired")
            error.response = SimpleNamespace(status_code=410)
            raise error
        send(record, body)

    service._send_sync = send_with_expiration
    result = asyncio.run(service.send_to_users(["student-1"], {
        "title": "Marks released",
        "message": "Open Cognify to view your result.",
        "event": "marks_released",
    }))

    assert result == {"sent": 1, "expired": 1, "failed": 0}
    assert "private feedback" not in sent[0][1]
    assert len(database.collection.records) == 1


def test_authenticated_routes_expose_vapid_key_and_manage_browser_subscription(monkeypatch):
    public_key = _subscription()["keys"]["p256dh"]
    monkeypatch.setenv("VAPID_PUBLIC_KEY", public_key)
    monkeypatch.setenv("VAPID_PRIVATE_KEY_PATH", "private.pem")
    monkeypatch.setenv("VAPID_SUBJECT", "mailto:admin@example.test")
    database = _Database()
    app = FastAPI()
    app.include_router(live_router, prefix="/api")
    app.state.live_quiz_service = LiveQuizService(push_service=_service(database))
    app.dependency_overrides[get_current_active_user] = lambda: {
        "id": "student-1", "role": "student",
    }

    with TestClient(app) as client:
        key_response = client.get("/api/live/push/vapid-public-key")
        register_response = client.post("/api/live/push/subscriptions", json=_subscription())
        delete_response = client.request(
            "DELETE", "/api/live/push/subscriptions", json={"endpoint": _subscription()["endpoint"]}
        )

    assert key_response.json() == {"public_key": public_key}
    assert register_response.status_code == 201 and register_response.json() == {"registered": True}
    assert delete_response.status_code == 204
