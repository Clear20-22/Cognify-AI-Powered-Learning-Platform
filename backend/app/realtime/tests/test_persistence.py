"""Restart recovery and failed-write behavior without touching the real database."""

import asyncio
from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest

from app.realtime.connections import NotificationBroker
from app.realtime.models import LiveQuizError
from app.realtime.repository import MemoryLiveRepository
from app.realtime.service import LiveQuizService


NOW = datetime(2026, 12, 4, 10, tzinfo=timezone.utc)


class FaultRepository(MemoryLiveRepository):
    """Fail before a commit, allowing the application rollback to be verified."""

    def __init__(self, clock=None):
        super().__init__(clock=clock)
        self.failures = set()

    def _fail(self, operation):
        if operation in self.failures:
            raise OSError("Storage is temporarily unavailable")

    async def initialize(self):
        self._fail("initialize")

    async def load_rooms(self, now):
        self._fail("load_rooms")
        return await super().load_rooms(now)

    async def save_room(self, room):
        self._fail("save_room")
        return await super().save_room(room)

    async def delete_rooms(self, codes):
        self._fail("delete_rooms")
        return await super().delete_rooms(codes)

    async def load_notifications(self, user_id, limit=50):
        self._fail("load_notifications")
        return await super().load_notifications(user_id, limit)

    async def save_notification(self, recipients, notification, history_size=50):
        self._fail("save_notification")
        return await super().save_notification(recipients, notification, history_size)

    async def dismiss_notifications(self, user_id, notification_ids):
        self._fail("dismiss_notifications")
        return await super().dismiss_notifications(user_id, notification_ids)


class Socket:
    def __init__(self):
        self.messages = []

    async def send_json(self, message):
        self.messages.append(deepcopy(message))

    async def close(self, code=1000):
        pass


def assert_storage_error(error):
    assert error.value.status_code == 503
    assert error.value.code == "storage_unavailable"


async def active_room(repository, teacher, student, payload, clock=None):
    service = LiveQuizService(repository=repository, clock=clock or (lambda: NOW))
    code = (await service.create_session(teacher, payload))["room_code"]
    await service.join_session(code, student)
    state = await service.advance(code, teacher)
    return service, code, state["question"]["id"]


def test_restart_restores_membership_original_question_deadline_answer_and_score(teacher, student, quiz_payload):
    async def scenario():
        repository = MemoryLiveRepository(clock=lambda: NOW)
        original, code, question_id = await active_room(repository, teacher, student, quiz_payload)
        await original.answer(code, student, question_id, 1)
        before = await original.snapshot(code, student)
        restarted = LiveQuizService(repository=repository, clock=lambda: NOW + timedelta(seconds=8))
        restored = await restarted.join_session(code, student)
        assert restored == before
        assert restored["submitted_answer"] == 1
        assert restored["leaderboard"][0]["score"] == 1000
        assert restored["question"]["id"] == question_id
        assert restored["question"]["started_at"] == NOW.isoformat()
        assert restored["question"]["deadline"] == (NOW + timedelta(seconds=30)).isoformat()
        assert "correct_answer" not in repr(restored)
        with pytest.raises(LiveQuizError) as duplicate:
            await restarted.answer(code, student, question_id, 1)
        assert duplicate.value.code == "already_answered"
        assert (await restarted.snapshot(code, student))["leaderboard"][0]["score"] == 1000
        with pytest.raises(LiveQuizError) as outsider:
            await restarted.snapshot(code, {**student, "id": "not-a-member"})
        assert outsider.value.status_code == 403

    asyncio.run(scenario())


def test_restart_preserves_question_expiry_instead_of_starting_timer_again(teacher, student, quiz_payload):
    async def scenario():
        repository = MemoryLiveRepository(clock=lambda: NOW)
        _, code, question_id = await active_room(repository, teacher, student, quiz_payload)
        restarted = LiveQuizService(repository=repository, clock=lambda: NOW + timedelta(seconds=31))
        with pytest.raises(LiveQuizError) as expired:
            await restarted.answer(code, student, question_id, 1)
        assert expired.value.code == "question_expired"
        assert (await restarted.snapshot(code, student))["leaderboard"][0]["score"] == 0

    asyncio.run(scenario())


def test_restart_restores_finished_standings_but_rejects_new_participants(teacher, student, quiz_payload):
    async def scenario():
        repository = MemoryLiveRepository(clock=lambda: NOW)
        original, code, question_id = await active_room(repository, teacher, student, quiz_payload)
        await original.answer(code, student, question_id, 1)
        finished = await original.end(code, teacher)
        restarted = LiveQuizService(repository=repository, clock=lambda: NOW + timedelta(minutes=5))
        state = await restarted.join_session(code, student)
        assert state["status"] == "finished"
        assert state["leaderboard"] == finished["leaderboard"]
        assert state["question"] is None
        with pytest.raises(LiveQuizError) as closed:
            await restarted.join_session(code, {**student, "id": "new-student"})
        assert closed.value.code == "room_closed"

    asyncio.run(scenario())


def test_expired_rooms_do_not_reappear_after_restart(teacher, student, quiz_payload):
    async def scenario():
        repository = MemoryLiveRepository(clock=lambda: NOW)
        original, code, _ = await active_room(repository, teacher, student, quiz_payload)
        await original.end(code, teacher)
        restarted = LiveQuizService(repository=repository, clock=lambda: NOW + timedelta(hours=2))
        with pytest.raises(LiveQuizError) as missing:
            await restarted.snapshot(code, student)
        assert missing.value.code == "room_not_found"

    asyncio.run(scenario())


@pytest.mark.parametrize("failure", ["initialize", "load_rooms"])
def test_initial_read_failure_returns_503_and_can_be_retried(failure, teacher, quiz_payload):
    async def scenario():
        repository = FaultRepository(clock=lambda: NOW)
        original = LiveQuizService(repository=repository, clock=lambda: NOW)
        code = (await original.create_session(teacher, quiz_payload))["room_code"]
        repository.failures.add(failure)
        restarted = LiveQuizService(repository=repository, clock=lambda: NOW)
        with pytest.raises(LiveQuizError) as error:
            await restarted.snapshot(code, teacher)
        assert_storage_error(error)
        repository.failures.clear()
        assert (await restarted.snapshot(code, teacher))["room_code"] == code

    asyncio.run(scenario())


def test_failed_creation_does_not_consume_room_capacity_or_create_a_ghost(teacher, quiz_payload):
    async def scenario():
        repository = FaultRepository(clock=lambda: NOW)
        service = LiveQuizService(repository=repository, clock=lambda: NOW, max_rooms=1)
        repository.failures.add("save_room")
        with pytest.raises(LiveQuizError) as error:
            await service.create_session(teacher, quiz_payload)
        assert_storage_error(error)
        assert await repository.load_rooms(NOW) == []
        repository.failures.clear()
        created = await service.create_session(teacher, quiz_payload)
        assert (await service.snapshot(created["room_code"], teacher))["status"] == "waiting"

    asyncio.run(scenario())


def test_failed_join_is_rolled_back_before_state_is_broadcast(teacher, student, quiz_payload):
    async def scenario():
        repository = FaultRepository(clock=lambda: NOW)
        service = LiveQuizService(repository=repository, clock=lambda: NOW)
        code = (await service.create_session(teacher, quiz_payload))["room_code"]
        host_socket = Socket()
        await service.connect(code, teacher, host_socket)
        previous_messages = deepcopy(host_socket.messages)
        repository.failures.add("save_room")
        with pytest.raises(LiveQuizError) as error:
            await service.join_session(code, student)
        assert_storage_error(error)
        assert (await service.snapshot(code, teacher))["participant_count"] == 0
        assert host_socket.messages == previous_messages
        with pytest.raises(LiveQuizError) as denied:
            await service.snapshot(code, student)
        assert denied.value.status_code == 403
        repository.failures.clear()
        assert (await service.join_session(code, student))["participant_count"] == 1

    asyncio.run(scenario())


@pytest.mark.parametrize("operation", ["advance", "end"])
def test_failed_host_changes_restore_status_question_and_deadline(operation, teacher, student, quiz_payload):
    async def scenario():
        repository = FaultRepository(clock=lambda: NOW)
        service, code, _ = await active_room(repository, teacher, student, quiz_payload)
        before = await service.snapshot(code, teacher)
        repository.failures.add("save_room")
        with pytest.raises(LiveQuizError) as error:
            await getattr(service, operation)(code, teacher)
        assert_storage_error(error)
        assert await service.snapshot(code, teacher) == before
        restarted = LiveQuizService(repository=repository, clock=lambda: NOW)
        assert await restarted.snapshot(code, teacher) == before
        repository.failures.clear()
        changed = await getattr(service, operation)(code, teacher)
        assert changed["status"] == ("finished" if operation == "end" else "active")
        if operation == "advance":
            assert changed["question_index"] == 1

    asyncio.run(scenario())


def test_failed_answer_does_not_lock_answer_or_award_uncommitted_points(teacher, student, quiz_payload):
    async def scenario():
        repository = FaultRepository(clock=lambda: NOW)
        service, code, question_id = await active_room(repository, teacher, student, quiz_payload)
        socket = Socket()
        await service.connect(code, student, socket)
        previous_messages = deepcopy(socket.messages)
        repository.failures.add("save_room")
        with pytest.raises(LiveQuizError) as error:
            await service.answer(code, student, question_id, 1)
        assert_storage_error(error)
        state = await service.snapshot(code, student)
        assert state["submitted_answer"] is None
        assert state["leaderboard"][0]["score"] == 0
        assert socket.messages == previous_messages
        repository.failures.clear()
        assert (await service.answer(code, student, question_id, 1))["type"] == "answer_accepted"
        restarted = LiveQuizService(repository=repository, clock=lambda: NOW)
        state = await restarted.snapshot(code, student)
        assert state["submitted_answer"] == 1
        assert state["leaderboard"][0]["score"] == 1000

    asyncio.run(scenario())


def test_expired_room_cleanup_failure_can_be_retried(teacher, quiz_payload):
    async def scenario():
        current = [NOW]
        repository = FaultRepository(clock=lambda: current[0])
        service = LiveQuizService(repository=repository, clock=lambda: current[0], room_ttl_seconds=10)
        await service.create_session(teacher, quiz_payload)
        current[0] += timedelta(seconds=11)
        repository.failures.add("delete_rooms")
        with pytest.raises(LiveQuizError) as error:
            await service.cleanup()
        assert_storage_error(error)
        repository.failures.clear()
        assert await service.cleanup() == 1
        assert await repository.load_rooms(current[0]) == []

    asyncio.run(scenario())


def test_broker_replays_private_history_after_a_new_instance_is_created():
    async def scenario():
        repository = MemoryLiveRepository(clock=lambda: NOW)
        original = NotificationBroker(repository=repository)
        message = await original.publish(["student-1"], "marks_released", "Results", "Your results are ready")
        restarted = NotificationBroker(repository=repository)
        socket = Socket()
        await restarted.subscribe("student-1", socket)
        assert socket.messages == [{"type": "notification", "notification": message}]
        assert await restarted.recent_history("student-1") == [message]
        assert await restarted.recent_history("student-2") == []

    asyncio.run(scenario())


def test_dismissed_notification_stays_deleted_after_restart_and_is_private():
    async def scenario():
        repository = MemoryLiveRepository(clock=lambda: NOW)
        broker = NotificationBroker(repository=repository)
        first = await broker.publish(["student-1", "student-2"], "assignment_created", "Work", "New work")
        second = await broker.publish(["student-1"], "quiz_published", "Quiz", "New quiz")
        assert await broker.dismiss("student-1", [first["id"]]) == [second]
        restarted = NotificationBroker(repository=repository)
        assert await restarted.recent_history("student-1") == [second]
        assert await restarted.recent_history("student-2") == [first]

    asyncio.run(scenario())


def test_clear_snapshot_does_not_remove_a_concurrently_published_notification():
    async def scenario():
        repository = MemoryLiveRepository(clock=lambda: NOW)
        broker = NotificationBroker(repository=repository)
        displayed = await broker.publish(["student-1"], "assignment_created", "Work", "New work")
        published, _ = await asyncio.gather(
            broker.publish(["student-1"], "quiz_published", "Quiz", "New quiz"),
            broker.dismiss("student-1", [displayed["id"]]),
        )
        restarted = NotificationBroker(repository=repository)
        assert await restarted.recent_history("student-1") == [published]

    asyncio.run(scenario())


@pytest.mark.parametrize("durable", [False, True])
def test_clear_all_is_consistent_with_and_without_a_repository(durable):
    async def scenario():
        repository = MemoryLiveRepository(clock=lambda: NOW) if durable else None
        broker = NotificationBroker(repository=repository)
        await broker.publish(["student-1"], "quiz_published", "Quiz", "New quiz")
        assert await broker.dismiss("student-1", None) == []
        assert await broker.recent_history("student-1") == []

    asyncio.run(scenario())


@pytest.mark.parametrize("operation", ["save_notification", "dismiss_notifications", "load_notifications"])
def test_notification_storage_failures_return_503_without_changing_cached_history(operation):
    async def scenario():
        repository = FaultRepository(clock=lambda: NOW)
        broker = NotificationBroker(repository=repository)
        original = await broker.publish(["student-1"], "quiz_published", "Quiz", "New quiz")
        socket = Socket()
        await broker.subscribe("student-1", socket)
        previous_messages = deepcopy(socket.messages)
        repository.failures.add(operation)
        with pytest.raises(LiveQuizError) as error:
            if operation == "save_notification":
                await broker.publish(["student-1"], "marks_released", "Results", "Your results")
            elif operation == "dismiss_notifications":
                await broker.dismiss("student-1", [original["id"]])
            else:
                await broker.recent_history("student-1")
        assert_storage_error(error)
        assert broker.recent("student-1") == [original]
        assert socket.messages == previous_messages
        repository.failures.clear()
        assert await NotificationBroker(repository=repository).recent_history("student-1") == [original]

    asyncio.run(scenario())
