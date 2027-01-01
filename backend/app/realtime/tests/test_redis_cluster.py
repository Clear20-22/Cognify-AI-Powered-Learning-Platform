import asyncio

import pytest

from app.realtime.repository import MemoryLiveRepository
from app.realtime.service import LiveQuizService


class _SharedRedis:
    def __init__(self):
        self.subscribers = {}
        self.locks = {}


class _FakePubSub:
    def __init__(self, shared):
        self.shared = shared
        self.queue = asyncio.Queue()
        self.channels = set()

    async def subscribe(self, channel):
        self.channels.add(channel)
        self.shared.subscribers.setdefault(channel, set()).add(self)

    async def listen(self):
        while True:
            yield await self.queue.get()

    async def aclose(self):
        for channel in self.channels:
            self.shared.subscribers.get(channel, set()).discard(self)


class _FakeLock:
    def __init__(self, lock):
        self.lock = lock

    async def acquire(self):
        await self.lock.acquire()
        return True

    async def release(self):
        self.lock.release()


class _FakeRedis:
    def __init__(self, shared):
        self.shared = shared

    def pubsub(self):
        return _FakePubSub(self.shared)

    async def publish(self, channel, data):
        message = {"type": "message", "data": data}
        for subscriber in list(self.shared.subscribers.get(channel, ())):
            subscriber.queue.put_nowait(message)

    def lock(self, name, **_kwargs):
        lock = self.shared.locks.setdefault(name, asyncio.Lock())
        return _FakeLock(lock)

    async def aclose(self):
        pass


class _Socket:
    def __init__(self):
        self.messages = []
        self.received = asyncio.Event()

    async def send_json(self, message):
        self.messages.append(message)
        self.received.set()

    async def close(self, **_kwargs):
        pass

    async def wait_for_session(self, participant_count):
        async def matching_state():
            while True:
                await self.received.wait()
                self.received.clear()
                if any(
                    message.get("type") == "state"
                    and message["session"]["participant_count"] == participant_count
                    for message in self.messages
                ):
                    return

        await asyncio.wait_for(matching_state(), timeout=1)

    async def wait_for_participant_count(self, participant_count):
        async def matching_update():
            while True:
                await self.received.wait()
                self.received.clear()
                if any(
                    message.get("type") == "participant_joined"
                    and message.get("participant_count") == participant_count
                    for message in self.messages
                ):
                    return

        await asyncio.wait_for(matching_update(), timeout=1)


@pytest.mark.asyncio
async def test_live_room_changes_reach_sockets_on_another_worker(teacher, student, quiz_payload):
    shared = _SharedRedis()
    repository = MemoryLiveRepository()
    first = LiveQuizService(repository=repository, redis_client=_FakeRedis(shared))
    second = LiveQuizService(repository=repository, redis_client=_FakeRedis(shared))
    host_socket = _Socket()
    try:
        session = await first.create_session(teacher, quiz_payload)
        await first.connect(session["room_code"], teacher, host_socket)
        await second.join_session(session["room_code"], student)

        await host_socket.wait_for_participant_count(1)

        update = next(
            message
            for message in reversed(host_socket.messages)
            if message.get("type") == "participant_joined"
        )
        assert update["participant_count"] == 1
        assert update["participant"]["user_id"] == student["id"]
    finally:
        await first.close()
        await second.close()


@pytest.mark.asyncio
async def test_private_notifications_reach_subscribers_on_another_worker():
    shared = _SharedRedis()
    repository = MemoryLiveRepository()
    first = LiveQuizService(repository=repository, redis_client=_FakeRedis(shared))
    second = LiveQuizService(repository=repository, redis_client=_FakeRedis(shared))
    socket = _Socket()
    try:
        await second.notifications.subscribe("student-1", socket)
        await first.notifications.publish(
            ["student-1"], "assignment_created", "New assignment", "Open your assignments."
        )

        async def notification_received():
            while True:
                await socket.received.wait()
                socket.received.clear()
                if any(message.get("type") == "notification" for message in socket.messages):
                    return

        await asyncio.wait_for(notification_received(), timeout=1)

        delivery = next(message for message in socket.messages if message.get("type") == "notification")
        assert delivery["notification"]["event"] == "assignment_created"
        assert delivery["notification"]["message"] == "Open your assignments."
    finally:
        await first.close()
        await second.close()


@pytest.mark.asyncio
async def test_shared_room_lock_rejects_concurrent_duplicate_answers(teacher, student, quiz_payload):
    shared = _SharedRedis()
    repository = MemoryLiveRepository()
    first = LiveQuizService(repository=repository, redis_client=_FakeRedis(shared))
    second = LiveQuizService(repository=repository, redis_client=_FakeRedis(shared))
    try:
        session = await first.create_session(teacher, quiz_payload)
        await first.join_session(session["room_code"], student)
        active = await first.advance(session["room_code"], teacher)
        question_id = active["question"]["id"]

        results = await asyncio.gather(
            first.answer(session["room_code"], student, question_id, 1),
            second.answer(session["room_code"], student, question_id, 1),
            return_exceptions=True,
        )

        assert sum(not isinstance(result, Exception) for result in results) == 1
        errors = [result for result in results if isinstance(result, Exception)]
        assert len(errors) == 1
        assert getattr(errors[0], "code", None) == "already_answered"
        state = await second.snapshot(session["room_code"], student)
        assert state["answered_count"] == 1
        assert state["leaderboard"][0]["score"] == 1000
    finally:
        await first.close()
        await second.close()
