"""Durability, expiration and recipient isolation without a production database."""

import asyncio
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from pymongo import UpdateOne

from app.realtime.repository import (
    MemoryLiveRepository, MongoLiveRepository, NOTIFICATION_RETENTION_SECONDS,
    UnavailableLiveRepository,
)


NOW = datetime(2026, 12, 4, 10, tzinfo=timezone.utc)


def room_document():
    return {
        "room_code": "ABC123", "host_id": "teacher-1", "title": "Revision",
        "created_at": NOW, "expires_at": NOW + timedelta(hours=6),
        "question_started_at": NOW, "status": "active", "question_index": 0,
        "questions": [{"id": "question-1", "correct_answer": 1}],
        "participants": {"student-1": {"score": 1000, "answers": {"question-1": 1}}},
    }


def mongo_fixture():
    rooms = MagicMock()
    notifications = MagicMock()
    for collection in (rooms, notifications):
        collection.create_index = AsyncMock()
        collection.replace_one = AsyncMock()
        collection.delete_many = AsyncMock()
        collection.find_one = AsyncMock()
        collection.find_one_and_update = AsyncMock()
        collection.update_one = AsyncMock()
        collection.bulk_write = AsyncMock()
    database = {"live_quiz_rooms": rooms, "live_notifications": notifications}
    return MongoLiveRepository(database, clock=lambda: NOW), rooms, notifications


def test_memory_restores_score_answers_and_deadline_without_sharing_mutable_state():
    async def scenario():
        repository = MemoryLiveRepository()
        document = room_document()
        await repository.save_room(document)
        document["participants"]["student-1"]["score"] = 0
        first = (await repository.load_rooms(NOW))[0]
        assert first["participants"]["student-1"]["score"] == 1000
        assert first["participants"]["student-1"]["answers"] == {"question-1": 1}
        assert first["question_started_at"] == NOW
        first["questions"].clear()
        second = (await repository.load_rooms(NOW))[0]
        assert second["questions"] == [{"id": "question-1", "correct_answer": 1}]

    asyncio.run(scenario())


def test_memory_expired_rooms_are_removed_and_deletion_is_idempotent():
    async def scenario():
        repository = MemoryLiveRepository()
        document = room_document()
        await repository.save_room(document)
        assert await repository.load_rooms(document["expires_at"]) == []
        assert await repository.load_rooms(NOW) == []
        await repository.save_room(document)
        await repository.delete_rooms(["ABC123", "ABC123", "MISSING"])
        assert await repository.load_rooms(NOW) == []

    asyncio.run(scenario())


def test_memory_notification_replay_is_bounded_private_and_copied():
    async def scenario():
        repository = MemoryLiveRepository(clock=lambda: NOW)
        for index in range(5):
            notification = {"id": str(index), "event": "marks_released", "message": "Your marks"}
            await repository.save_notification(["student-1", "student-1"], notification, history_size=3)
            notification["message"] = "changed outside repository"
        assert await repository.load_notifications("student-2") == []
        items = await repository.load_notifications("student-1")
        assert [item["id"] for item in items] == ["2", "3", "4"]
        assert all(item["message"] == "Your marks" for item in items)
        items[-1]["message"] = "changed by caller"
        assert (await repository.load_notifications("student-1", limit=1))[0]["message"] == "Your marks"
        assert await repository.load_notifications("student-1", limit=0) == []

    asyncio.run(scenario())


def test_memory_notification_replay_expires_after_retention():
    async def scenario():
        current = [NOW]
        repository = MemoryLiveRepository(clock=lambda: current[0])
        await repository.save_notification(["student-1"], {"id": "notification-1"})
        current[0] += timedelta(seconds=NOTIFICATION_RETENTION_SECONDS)
        assert await repository.load_notifications("student-1") == []

    asyncio.run(scenario())


def test_memory_dismissal_is_per_recipient_and_survives_a_new_history_read():
    async def scenario():
        repository = MemoryLiveRepository(clock=lambda: NOW)
        for notification_id in ("first", "second", "third"):
            await repository.save_notification(["student-1", "student-2"], {"id": notification_id})
        remaining = await repository.dismiss_notifications("student-1", ["second", "missing"])
        assert [item["id"] for item in remaining] == ["first", "third"]
        assert len(await repository.load_notifications("student-2")) == 3
        remaining.clear()
        assert len(await repository.load_notifications("student-1")) == 2
        assert await repository.dismiss_notifications("student-1", None) == []
        assert await repository.load_notifications("student-1") == []
        assert await repository.dismiss_notifications("unknown", None) == []

    asyncio.run(scenario())


def test_mongo_initializes_indexes_once_even_with_concurrent_requests():
    async def scenario():
        repository, rooms, notifications = mongo_fixture()
        await asyncio.gather(*(repository.initialize() for _ in range(6)))
        assert rooms.create_index.await_count == 2
        rooms.create_index.assert_any_await("expires_at", expireAfterSeconds=0, name="live_room_expiry")
        notifications.create_index.assert_awaited_once_with(
            "updated_at", expireAfterSeconds=NOTIFICATION_RETENTION_SECONDS,
            name="live_notification_expiry",
        )
        assert repository.persistent is True

    asyncio.run(scenario())


def test_mongo_failed_initialization_can_be_retried():
    async def scenario():
        repository, rooms, _ = mongo_fixture()
        rooms.create_index.side_effect = OSError("database unavailable")
        with pytest.raises(OSError):
            await repository.initialize()
        rooms.create_index.side_effect = None
        await repository.initialize()
        assert repository._initialized is True

    asyncio.run(scenario())


def test_mongo_room_restore_filters_expiry_and_normalizes_naive_utc_dates():
    async def scenario():
        repository, rooms, _ = mongo_fixture()
        original = room_document()
        original["_id"] = original["room_code"]
        for field in ("created_at", "expires_at", "question_started_at"):
            original[field] = original[field].replace(tzinfo=None)
        rooms.find.return_value.to_list = AsyncMock(return_value=[original])
        restored = (await repository.load_rooms(NOW))[0]
        rooms.find.assert_called_once_with({"expires_at": {"$gt": NOW}})
        assert restored["created_at"] == NOW
        assert restored["question_started_at"] == NOW
        assert "_id" not in restored
        assert original["created_at"].tzinfo is None
        assert restored["participants"]["student-1"]["score"] == 1000

    asyncio.run(scenario())


def test_mongo_saves_complete_room_snapshot_under_its_room_code():
    async def scenario():
        repository, rooms, _ = mongo_fixture()
        original = room_document()
        expected = deepcopy(original)
        await repository.save_room(original)
        rooms.replace_one.assert_awaited_once_with(
            {"_id": "ABC123"}, {"_id": "ABC123", **expected}, upsert=True,
        )
        assert "_id" not in original
        await repository.delete_rooms(["ABC123", "ABC123"])
        rooms.delete_many.assert_awaited_once_with({"_id": {"$in": ["ABC123"]}})

    asyncio.run(scenario())


def test_mongo_notification_replay_queries_only_the_authenticated_recipient():
    async def scenario():
        repository, _, notifications = mongo_fixture()
        notifications.find_one.return_value = {"notifications": [{"id": "private-1"}]}
        history = await repository.load_notifications("student-1", limit=10)
        notifications.find_one.assert_awaited_once_with(
            {"_id": "student-1", "updated_at": {"$gt": NOW - timedelta(seconds=NOTIFICATION_RETENTION_SECONDS)}},
            {"_id": 0, "notifications": {"$slice": -10}},
        )
        history[0]["id"] = "caller-edited"
        assert notifications.find_one.return_value["notifications"][0]["id"] == "private-1"

    asyncio.run(scenario())


def test_mongo_notification_append_is_atomic_bounded_and_deduplicates_recipients():
    async def scenario():
        repository, _, notifications = mongo_fixture()
        notification = {"id": "private-1", "event": "marks_released"}
        await repository.save_notification(["student-1", "student-1", "student-2"], notification, history_size=3)
        notifications.bulk_write.assert_awaited_once_with(
            [UpdateOne(
                {"_id": user_id},
                {"$push": {"notifications": {"$each": [notification], "$slice": -3}},
                 "$set": {"updated_at": NOW}},
                upsert=True,
            ) for user_id in ("student-1", "student-2")],
            ordered=False,
        )
        notifications.update_one.assert_not_awaited()

    asyncio.run(scenario())


def test_mongo_notification_publish_batches_the_maximum_class_size_in_one_database_command():
    async def scenario():
        repository, _, notifications = mongo_fixture()
        notification = {"id": "class-update", "event": "quiz_published"}
        recipients = [f"student-{index}" for index in range(500)]
        await repository.save_notification(recipients, notification)
        notifications.bulk_write.assert_awaited_once()
        operations = notifications.bulk_write.await_args.args[0]
        assert operations == [UpdateOne(
            {"_id": user_id},
            {"$push": {"notifications": {"$each": [notification], "$slice": -50}},
             "$set": {"updated_at": NOW}}, upsert=True,
        ) for user_id in recipients]

    asyncio.run(scenario())


def test_mongo_notification_with_no_recipients_does_not_issue_an_empty_bulk_command():
    async def scenario():
        repository, _, notifications = mongo_fixture()
        await repository.save_notification([], {"id": "no-recipients"})
        notifications.bulk_write.assert_not_awaited()

    asyncio.run(scenario())


def test_unavailable_repository_never_acknowledges_an_operation():
    async def scenario():
        repository = UnavailableLiveRepository()
        operations = [
            repository.initialize(), repository.load_rooms(NOW),
            repository.save_room(room_document()), repository.delete_rooms(["ABC123"]),
            repository.load_notifications("student-1"),
            repository.save_notification(["student-1"], {"id": "not-saved"}),
            repository.dismiss_notifications("student-1", None),
        ]
        for operation in operations:
            with pytest.raises(ConnectionError, match="storage is unavailable"):
                await operation

    asyncio.run(scenario())


@pytest.mark.parametrize("notification_ids", [["private-1", "private-1"], None])
def test_mongo_dismisses_only_the_selected_recipient_and_returns_the_atomic_result(notification_ids):
    async def scenario():
        repository, _, notifications = mongo_fixture()
        notifications.find_one_and_update.return_value = {"notifications": [{"id": "private-2"}]}
        remaining = await repository.dismiss_notifications("student-1", notification_ids)
        expected_update = ({"$set": {"notifications": []}} if notification_ids is None else
                           {"$pull": {"notifications": {"id": {"$in": ["private-1"]}}}})
        notifications.find_one_and_update.assert_awaited_once_with(
            {"_id": "student-1", "updated_at": {"$gt": NOW - timedelta(seconds=NOTIFICATION_RETENTION_SECONDS)}},
            expected_update, projection={"_id": 0, "notifications": 1}, return_document=True,
        )
        assert remaining == [{"id": "private-2"}]

    asyncio.run(scenario())


@pytest.mark.parametrize("operation", ["save_room", "delete_rooms", "load_notifications", "save_notification", "dismiss_notifications"])
def test_database_failures_are_not_reported_as_success(operation):
    async def scenario():
        repository, rooms, notifications = mongo_fixture()
        rooms.replace_one.side_effect = OSError("unavailable")
        rooms.delete_many.side_effect = OSError("unavailable")
        notifications.find_one.side_effect = OSError("unavailable")
        notifications.update_one.side_effect = OSError("unavailable")
        notifications.bulk_write.side_effect = OSError("unavailable")
        notifications.find_one_and_update.side_effect = OSError("unavailable")
        arguments = {
            "save_room": (room_document(),), "delete_rooms": (["ABC123"],),
            "load_notifications": ("student-1",),
            "save_notification": (["student-1"], {"id": "notification-1"}),
            "dismiss_notifications": ("student-1", ["notification-1"]),
        }
        with pytest.raises(OSError, match="unavailable"):
            await getattr(repository, operation)(*arguments[operation])

    asyncio.run(scenario())
