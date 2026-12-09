"""Select the existing app database and fail closed if configured storage is down."""

import asyncio
from types import SimpleNamespace

import pytest


pytest.importorskip("jose")
pytest.importorskip("passlib")

from app.api.v1.live import get_live_service
from app.api.v1 import live
from app.realtime.models import LiveQuizError
from app.realtime.repository import (
    MemoryLiveRepository, MongoLiveRepository, UnavailableLiveRepository,
)
from app.realtime.webpush import WebPushService


class ConnectedDatabase:
    """Only collection access is allowed; no truthiness check or network call."""

    name = "cognify_db"

    def __init__(self):
        self.collections = {
            "live_quiz_rooms": object(),
            "live_notifications": object(),
            "web_push_subscriptions": object(),
        }

    def __bool__(self):
        raise AssertionError("Mongo Database objects cannot be tested for truthiness")

    def __getitem__(self, name):
        return self.collections[name]


def connection(store=None):
    state = SimpleNamespace()
    if store is not None:
        state.data_store = store
    return SimpleNamespace(app=SimpleNamespace(state=state))


def test_factory_uses_the_already_connected_app_database_without_another_client(monkeypatch):
    monkeypatch.setenv("MONGODB_URI", "configured-but-never-used-by-this-test")
    database = ConnectedDatabase()
    request = connection(SimpleNamespace(db=database))
    service = get_live_service(request)
    assert isinstance(service.repository, MongoLiveRepository)
    assert service.repository.rooms is database.collections["live_quiz_rooms"]
    assert service.repository.notifications is database.collections["live_notifications"]
    assert service.notifications.repository is service.repository
    assert isinstance(service.notifications.push_service, WebPushService)
    assert service.notifications.push_service.collection is database.collections["web_push_subscriptions"]
    assert get_live_service(request) is service


@pytest.mark.parametrize("store", [None, SimpleNamespace(), SimpleNamespace(db=None)])
def test_factory_preserves_memory_mode_only_when_no_mongo_uri_was_configured(monkeypatch, store):
    monkeypatch.delenv("MONGODB_URI", raising=False)
    assert isinstance(get_live_service(connection(store)).repository, MemoryLiveRepository)


@pytest.mark.parametrize("store", [None, SimpleNamespace(), SimpleNamespace(db=None)])
def test_configured_but_disconnected_mongo_rejects_live_operations_instead_of_losing_state(monkeypatch, store, teacher, quiz_payload):
    monkeypatch.setenv("MONGODB_URI", "configured-but-never-used-by-this-test")
    service = get_live_service(connection(store))
    assert isinstance(service.repository, UnavailableLiveRepository)

    async def scenario():
        for operation in (
            service.create_session(teacher, quiz_payload),
            service.notifications.recent_history("student-1"),
            service.notifications.publish(["student-1"], "quiz_published", "Quiz", "New quiz"),
        ):
            with pytest.raises(LiveQuizError) as error:
                await operation
            assert error.value.status_code == 503
            assert error.value.code == "storage_unavailable"

    asyncio.run(scenario())


def test_redis_requires_persistent_mongo_storage(monkeypatch):
    monkeypatch.delenv("MONGODB_URI", raising=False)
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
    service = get_live_service(connection())
    assert isinstance(service.repository, UnavailableLiveRepository)
    asyncio.run(service.close())


@pytest.mark.parametrize("stream", ["room", "notifications"])
def test_storage_failure_closes_sockets_with_a_retryable_code_not_an_auth_denial(monkeypatch, stream, teacher):
    monkeypatch.setenv("MONGODB_URI", "configured-but-never-used-by-this-test")
    request = connection(SimpleNamespace())

    class Socket:
        app = request.app

        def __init__(self):
            self.messages = []
            self.close_code = None

        async def accept(self):
            pass

        async def send_json(self, message):
            self.messages.append(message)

        async def close(self, code):
            self.close_code = code

    async def authenticate(_socket):
        return teacher, "test-token"

    monkeypatch.setattr(live, "authenticate_socket", authenticate)

    async def scenario():
        socket = Socket()
        if stream == "room":
            await live.live_socket(socket, "ABC123")
        else:
            await live.notification_socket(socket)
        assert socket.close_code == 1013
        assert socket.messages[0]["type"] == "error"
        assert socket.messages[0]["code"] == "storage_unavailable"

    asyncio.run(scenario())
