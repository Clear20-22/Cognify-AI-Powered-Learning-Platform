"""Durable room and private notification repositories (FR-RT-06/07)."""

import asyncio
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from typing import Protocol

from pymongo import ReturnDocument, UpdateOne


NOTIFICATION_RETENTION_SECONDS = 30 * 24 * 60 * 60


def _utc(value: datetime) -> datetime:
    """Motor normally returns naive UTC dates unless tz_aware is configured."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _room_document(room: dict) -> dict:
    document = deepcopy(room)
    document.pop("_id", None)
    if not isinstance(document.get("room_code"), str) or not document["room_code"]:
        raise ValueError("A persisted room must have a room_code")
    for field in ("created_at", "expires_at"):
        if not isinstance(document.get(field), datetime):
            raise ValueError(f"A persisted room must have a datetime {field}")
        document[field] = _utc(document[field])
    if document.get("question_started_at") is not None:
        if not isinstance(document["question_started_at"], datetime):
            raise ValueError("question_started_at must be a datetime or None")
        document["question_started_at"] = _utc(document["question_started_at"])
    return document


class LiveRepository(Protocol):
    """The engine persists plain state; locks and sockets remain process local."""

    persistent: bool

    async def initialize(self): ...
    async def load_rooms(self, now: datetime) -> list[dict]: ...
    async def load_room(self, room_code: str) -> dict | None: ...
    async def count_rooms(self, now: datetime) -> int: ...
    async def save_room(self, room: dict): ...
    async def delete_rooms(self, room_codes): ...
    async def load_notifications(self, user_id: str, limit: int = 50) -> list[dict]: ...
    async def save_notification(self, recipient_ids, notification: dict, history_size: int = 50): ...
    async def dismiss_notifications(self, user_id: str, notification_ids: list[str] | None) -> list[dict]: ...
    async def delete_notifications(self, user_id: str): ...


class UnavailableLiveRepository:
    """Fail closed when configured Mongo storage did not connect at startup."""

    persistent = True

    async def initialize(self):
        raise ConnectionError("Configured live quiz storage is unavailable")

    async def load_rooms(self, now: datetime) -> list[dict]:
        await self.initialize()

    async def load_room(self, room_code: str) -> dict | None:
        await self.initialize()

    async def count_rooms(self, now: datetime) -> int:
        await self.initialize()

    async def save_room(self, room: dict):
        await self.initialize()

    async def delete_rooms(self, room_codes):
        await self.initialize()

    async def load_notifications(self, user_id: str, limit: int = 50) -> list[dict]:
        await self.initialize()

    async def save_notification(self, recipient_ids, notification: dict, history_size: int = 50):
        await self.initialize()

    async def dismiss_notifications(self, user_id: str, notification_ids: list[str] | None) -> list[dict]:
        await self.initialize()

    async def delete_notifications(self, user_id: str):
        await self.initialize()


class MemoryLiveRepository:
    """Isolated fallback for local demos/tests when MongoDB is not configured."""

    persistent = False

    def __init__(self, clock=None):
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._rooms: dict[str, dict] = {}
        self._notifications: dict[str, dict] = {}
        self._lock = asyncio.Lock()

    async def initialize(self):
        pass

    async def load_rooms(self, now: datetime) -> list[dict]:
        now = _utc(now)
        async with self._lock:
            expired = [code for code, room in self._rooms.items() if room["expires_at"] <= now]
            for code in expired:
                self._rooms.pop(code)
            return deepcopy(list(self._rooms.values()))

    async def load_room(self, room_code: str) -> dict | None:
        async with self._lock:
            room = self._rooms.get(room_code)
            return deepcopy(room) if room else None

    async def count_rooms(self, now: datetime) -> int:
        now = _utc(now)
        async with self._lock:
            return sum(room["expires_at"] > now for room in self._rooms.values())

    async def save_room(self, room: dict):
        document = _room_document(room)
        async with self._lock:
            self._rooms[document["room_code"]] = document

    async def delete_rooms(self, room_codes):
        async with self._lock:
            for code in room_codes:
                self._rooms.pop(code, None)

    async def load_notifications(self, user_id: str, limit: int = 50) -> list[dict]:
        if limit < 1:
            return []
        async with self._lock:
            record = self._notifications.get(user_id)
            cutoff = _utc(self.clock()) - timedelta(seconds=NOTIFICATION_RETENTION_SECONDS)
            if record is None or record["updated_at"] <= cutoff:
                self._notifications.pop(user_id, None)
                return []
            return deepcopy(record["notifications"][-limit:])

    async def save_notification(self, recipient_ids, notification: dict, history_size: int = 50):
        if history_size < 1:
            raise ValueError("Notification history size must be positive")
        async with self._lock:
            for user_id in dict.fromkeys(recipient_ids):
                record = self._notifications.setdefault(user_id, {"notifications": []})
                record["notifications"].append(deepcopy(notification))
                record["notifications"] = record["notifications"][-history_size:]
                record["updated_at"] = _utc(self.clock())

    async def dismiss_notifications(self, user_id: str, notification_ids: list[str] | None) -> list[dict]:
        async with self._lock:
            record = self._notifications.get(user_id)
            cutoff = _utc(self.clock()) - timedelta(seconds=NOTIFICATION_RETENTION_SECONDS)
            if record is None or record["updated_at"] <= cutoff:
                self._notifications.pop(user_id, None)
                return []
            dismissed = set(notification_ids or ())
            record["notifications"] = [
                item for item in record["notifications"]
                if notification_ids is not None and item.get("id") not in dismissed
            ]
            return deepcopy(record["notifications"])

    async def delete_notifications(self, user_id: str):
        async with self._lock:
            self._notifications.pop(user_id, None)


class MongoLiveRepository:
    """Use the application's existing Mongo database, without a second client.

    Notifications are stored in one bounded document per recipient. This keeps
    replay private and makes concurrent appends atomic without extra pruning.
    Database failures propagate so the engine cannot acknowledge unsaved scores.
    """

    persistent = True

    def __init__(self, database, clock=None):
        self.rooms = database["live_quiz_rooms"]
        self.notifications = database["live_notifications"]
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._initialized = False
        self._initialize_lock = asyncio.Lock()

    async def initialize(self):
        async with self._initialize_lock:
            if self._initialized:
                return
            await self.rooms.create_index("expires_at", expireAfterSeconds=0, name="live_room_expiry")
            await self.rooms.create_index("host_id", name="live_room_host")
            await self.notifications.create_index(
                "updated_at", expireAfterSeconds=NOTIFICATION_RETENTION_SECONDS,
                name="live_notification_expiry",
            )
            self._initialized = True

    async def load_rooms(self, now: datetime) -> list[dict]:
        documents = await self.rooms.find({"expires_at": {"$gt": _utc(now)}}).to_list(length=None)
        return [_room_document(document) for document in documents]

    async def load_room(self, room_code: str) -> dict | None:
        document = await self.rooms.find_one({"_id": room_code})
        return _room_document(document) if document else None

    async def count_rooms(self, now: datetime) -> int:
        return await self.rooms.count_documents({"expires_at": {"$gt": _utc(now)}})

    async def save_room(self, room: dict):
        document = _room_document(room)
        await self.rooms.replace_one(
            {"_id": document["room_code"]}, {"_id": document["room_code"], **document},
            upsert=True,
        )

    async def delete_rooms(self, room_codes):
        codes = list(dict.fromkeys(room_codes))
        if codes:
            await self.rooms.delete_many({"_id": {"$in": codes}})

    async def load_notifications(self, user_id: str, limit: int = 50) -> list[dict]:
        if limit < 1:
            return []
        cutoff = _utc(self.clock()) - timedelta(seconds=NOTIFICATION_RETENTION_SECONDS)
        document = await self.notifications.find_one(
            {"_id": user_id, "updated_at": {"$gt": cutoff}},
            {"_id": 0, "notifications": {"$slice": -limit}},
        )
        return deepcopy(document.get("notifications", [])) if document else []

    async def save_notification(self, recipient_ids, notification: dict, history_size: int = 50):
        if history_size < 1:
            raise ValueError("Notification history size must be positive")
        updated_at = _utc(self.clock())
        updates = [
            UpdateOne(
                {"_id": user_id},
                {"$push": {"notifications": {"$each": [deepcopy(notification)], "$slice": -history_size}},
                 "$set": {"updated_at": updated_at}},
                upsert=True,
            )
            for user_id in dict.fromkeys(recipient_ids)
        ]
        if updates:
            await self.notifications.bulk_write(updates, ordered=False)

    async def dismiss_notifications(self, user_id: str, notification_ids: list[str] | None) -> list[dict]:
        cutoff = _utc(self.clock()) - timedelta(seconds=NOTIFICATION_RETENTION_SECONDS)
        update = ({"$set": {"notifications": []}} if notification_ids is None
                  else {"$pull": {"notifications": {"id": {"$in": list(dict.fromkeys(notification_ids))}}}})
        document = await self.notifications.find_one_and_update(
            {"_id": user_id, "updated_at": {"$gt": cutoff}}, update,
            projection={"_id": 0, "notifications": 1}, return_document=ReturnDocument.AFTER,
        )
        return deepcopy(document.get("notifications", [])) if document else []

    async def delete_notifications(self, user_id: str):
        await self.notifications.delete_one({"_id": user_id})
