"""Server-authoritative live quiz state and scoring (FR-RT-01..06)."""

import asyncio
import logging
import re
import secrets
import string
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable
from uuid import uuid4
from copy import deepcopy

from .connections import LiveConnectionManager, NotificationBroker, RedisEventBus
from .models import LiveQuizError, LiveSessionCreate
from .repository import MemoryLiveRepository


logger = logging.getLogger(__name__)


@dataclass
class _Participant:
    user_id: str
    name: str
    score: int = 0
    answers: dict[str, int] = field(default_factory=dict)


@dataclass
class _Room:
    room_code: str
    host_id: str
    title: str
    questions: list
    created_at: datetime
    expires_at: datetime
    status: str = "waiting"
    question_index: int = -1
    question_started_at: datetime | None = None
    participants: dict[str, _Participant] = field(default_factory=dict)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class LiveQuizService:
    """Durable server state with optional Redis coordination across workers."""

    def __init__(self, clock: Callable[[], datetime] | None = None, max_rooms=100,
                 max_participants=500, room_ttl_seconds=21600,
                 finished_ttl_seconds=3600, connections=None, notifications=None,
                 repository=None, redis_client=None, push_service=None):
        if min(max_rooms, max_participants, room_ttl_seconds, finished_ttl_seconds) < 1:
            raise ValueError("Live quiz capacity and expiry limits must be positive")
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.max_rooms = max_rooms
        self.max_participants = max_participants
        self.room_ttl_seconds = room_ttl_seconds
        self.finished_ttl_seconds = finished_ttl_seconds
        self.connections = connections or LiveConnectionManager()
        self.repository = repository if repository is not None else MemoryLiveRepository(clock=self.clock)
        self.redis_client = redis_client
        self.event_bus = RedisEventBus(redis_client) if redis_client is not None else None
        self.notifications = notifications or NotificationBroker(
            repository=self.repository, event_bus=self.event_bus,
            ensure_started=self.initialize, push_service=push_service
        )
        if notifications is not None:
            notifications.event_bus = self.event_bus
            notifications.ensure_started = self.initialize
        self._rooms: dict[str, _Room] = {}
        self._rooms_lock = asyncio.Lock()
        self._initialized = False
        self._initialize_lock = asyncio.Lock()

    @staticmethod
    def _document(room):
        return {
            "room_code": room.room_code, "host_id": room.host_id,
            "title": room.title, "questions": deepcopy(room.questions),
            "created_at": room.created_at, "expires_at": room.expires_at,
            "status": room.status, "question_index": room.question_index,
            "question_started_at": room.question_started_at,
            "participants": [{"user_id": participant.user_id, "name": participant.name,
                              "score": participant.score, "answers": dict(participant.answers)}
                             for participant in room.participants.values()],
        }

    @staticmethod
    def _restore(document):
        values = deepcopy(document)
        values.pop("_id", None)
        values["participants"] = {
            item["user_id"]: _Participant(**item) for item in values.get("participants", [])
        }
        return _Room(**values)

    async def initialize(self):
        async with self._initialize_lock:
            if self._initialized:
                return
            try:
                await self.repository.initialize()
                rooms = await self.repository.load_rooms(self._now())
                restored = {item["room_code"]: self._restore(item) for item in rooms}
            except Exception as exc:
                logger.warning("Live storage initialization failed (%s)", type(exc).__name__)
                raise LiveQuizError(503, "storage_unavailable", "Live quiz storage is unavailable. Please retry.") from exc
            self._rooms.update(restored)
            if self.event_bus is not None:
                await self.event_bus.start(self._on_cluster_event)
            self._initialized = True

    async def close(self):
        if self.event_bus is not None:
            await self.event_bus.close()
        if self.redis_client is not None:
            await self.redis_client.aclose()

    async def _on_cluster_event(self, message):
        event = message.get("event")
        if event == "room_changed":
            room_code = message.get("room_code")
            if isinstance(room_code, str):
                try:
                    room = await self._refresh_room(room_code)
                except LiveQuizError as exc:
                    if exc.status_code != 404:
                        raise
                    return
                await self._broadcast(room, publish_cluster=False)
        elif event == "participant_joined":
            room_code = message.get("room_code")
            participant = message.get("participant")
            participant_count = message.get("participant_count")
            if (isinstance(room_code, str) and isinstance(participant, dict)
                    and isinstance(participant.get("user_id"), str)
                    and isinstance(participant.get("name"), str)
                    and type(participant.get("score")) is int
                    and type(participant.get("answered_count")) is int
                    and type(participant_count) is int and participant_count >= 0):
                await self.connections.broadcast_participant_joined(
                    room_code, participant, participant_count
                )
        elif event == "notification":
            user_id = message.get("user_id")
            notification = message.get("notification")
            if isinstance(user_id, str) and isinstance(notification, dict):
                await self.notifications.deliver_remote(user_id, notification)
        elif event == "notification_dismissed":
            user_id = message.get("user_id")
            if isinstance(user_id, str):
                await self.notifications.refresh_remote_history(user_id)
        elif event == "notification_user_deleted":
            user_id = message.get("user_id")
            if isinstance(user_id, str):
                await self.notifications.forget_remote_user(user_id)

    async def _refresh_room(self, code):
        document = await self.repository.load_room(code)
        if document is None or self._now() >= document["expires_at"]:
            async with self._rooms_lock:
                self._rooms.pop(code, None)
            raise LiveQuizError(404, "room_not_found", "This live quiz room does not exist")
        room = self._restore(document)
        async with self._rooms_lock:
            self._rooms[code] = room
        return room

    @asynccontextmanager
    async def _distributed_lock(self, name):
        if self.redis_client is None:
            yield
            return
        lock = self.redis_client.lock(name, timeout=30, blocking_timeout=5)
        try:
            acquired = await lock.acquire()
        except Exception as exc:
            logger.warning("Redis live lock acquisition failed (%s)", type(exc).__name__)
            raise LiveQuizError(503, "realtime_unavailable", "Shared live quiz state is unavailable.") from exc
        if not acquired:
            raise LiveQuizError(503, "realtime_busy", "This live quiz is busy; please retry.")
        try:
            yield
        finally:
            try:
                await lock.release()
            except Exception as exc:
                logger.error("Redis live lock release failed (%s)", type(exc).__name__)
                raise LiveQuizError(503, "realtime_unavailable", "Shared live quiz state is unavailable.") from exc

    @asynccontextmanager
    async def _mutate_room(self, code):
        await self.initialize()
        code = self.normalize_code(code)
        if self.event_bus is None:
            room = await self._room(code)
            async with room.lock:
                yield room
            return
        async with self._distributed_lock(f"cognify:live:room:{code}"):
            room = await self._refresh_room(code)
            async with room.lock:
                yield room

    async def _persist(self, room, previous=None):
        try:
            await self.repository.save_room(self._document(room))
        except Exception as exc:
            if previous is not None:
                restored = self._restore(previous)
                for key, value in vars(restored).items():
                    if key != "lock":
                        setattr(room, key, value)
            logger.warning("Live room save failed (%s)", type(exc).__name__)
            raise LiveQuizError(503, "storage_unavailable", "Your change could not be saved. Please retry.") from exc

    async def _notify(self, room, event):
        if not room.participants:
            return
        title = "Live quiz started" if event == "quiz_published" else "Live quiz results ready"
        message = (f"{room.title} has started." if event == "quiz_published"
                   else f"Your results for {room.title} are available.")
        try:
            await self.notifications.publish(list(room.participants), event, title, message, room.room_code)
        except LiveQuizError:
            logger.warning("Live quiz notification could not be delivered")

    def _now(self):
        now = self.clock()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        return now

    @staticmethod
    def normalize_code(code: str):
        if not isinstance(code, str) or not re.fullmatch(r"[A-Z0-9]{6}", code.strip().upper()):
            raise LiveQuizError(400, "invalid_room_code", "Enter a 6-character room code")
        return code.strip().upper()

    @staticmethod
    def _identity(user):
        if not isinstance(user, dict) or not isinstance(user.get("id"), str) or not user["id"]:
            raise LiveQuizError(401, "unauthenticated", "Sign in to use live quizzes")
        if user.get("is_active", True) is False:
            raise LiveQuizError(403, "inactive_user", "This account is inactive")
        role = getattr(user.get("role"), "value", user.get("role"))
        role = str(role or "").lower()
        if role not in {"student", "teacher", "admin"}:
            raise LiveQuizError(403, "role_required", "An assigned account role is required")
        return user["id"], role

    async def cleanup(self):
        """Remove expired rooms; also called on room creation and lookup."""
        await self.initialize()
        now = self._now()
        async with self._rooms_lock:
            candidates = [room for room in self._rooms.values() if now >= room.expires_at]
        expired_count = 0
        for room in candidates:
            async with room.lock:
                async with self._rooms_lock:
                    if self._rooms.get(room.room_code) is not room or self._now() < room.expires_at:
                        continue
                    try:
                        await self.repository.delete_rooms([room.room_code])
                    except Exception as exc:
                        raise LiveQuizError(503, "storage_unavailable", "Live quiz storage is unavailable. Please retry.") from exc
                    self._rooms.pop(room.room_code, None)
                await self.connections.close_room(room.room_code)
                expired_count += 1
        return expired_count

    async def _room(self, code):
        await self.initialize()
        code = self.normalize_code(code)
        async with self._rooms_lock:
            room = self._rooms.get(code)
            if room is None:
                raise LiveQuizError(404, "room_not_found", "This live quiz room does not exist")
        if self._now() >= room.expires_at:
            await self.cleanup()
            raise LiveQuizError(410, "room_expired", "This live quiz room has expired")
        return room

    def _check_alive(self, room):
        if self._rooms.get(room.room_code) is not room or self._now() >= room.expires_at:
            raise LiveQuizError(410, "room_expired", "This live quiz room has expired")

    def _host(self, room, user):
        user_id, role = self._identity(user)
        if role != "teacher" or user_id != room.host_id:
            raise LiveQuizError(403, "host_required", "Only this room's teacher can control the session")
        return user_id

    @staticmethod
    def _question(room):
        if room.status != "active":
            return None
        return room.questions[room.question_index]

    def _snapshot(self, room, user_id):
        question = self._question(room)
        public_question = None
        if question:
            public_question = {
                "id": question["id"],
                "question": question["question"],
                "options": list(question["options"]),
                "time_limit_seconds": question["time_limit_seconds"],
                "started_at": room.question_started_at.isoformat(),
                "deadline": (room.question_started_at + timedelta(seconds=question["time_limit_seconds"])).isoformat(),
            }
        ranked = sorted(room.participants.values(), key=lambda participant: (-participant.score, participant.name.casefold(), participant.user_id))
        leaderboard = [{"rank": rank, "user_id": participant.user_id, "name": participant.name,
                        "score": participant.score, "answered_count": len(participant.answers)}
                       for rank, participant in enumerate(ranked, start=1)]
        participant = room.participants.get(user_id)
        return {
            "room_code": room.room_code,
            "title": room.title,
            "status": room.status,
            "question_index": room.question_index,
            "question_count": len(room.questions),
            "question": public_question,
            "leaderboard": leaderboard,
            "participant_count": len(room.participants),
            "answered_count": sum(question["id"] in item.answers for item in ranked) if question else 0,
            "is_host": user_id == room.host_id,
            "submitted_answer": participant.answers.get(question["id"]) if participant and question else None,
            "notifications": [],
        }

    async def _broadcast(self, room, publish_cluster=True):
        state = self._snapshot(room, room.host_id)
        question = self._question(room)

        def snapshot_for(user_id):
            participant = room.participants.get(user_id)
            return {**state,
                    "is_host": user_id == room.host_id,
                    "submitted_answer": participant.answers.get(question["id"]) if participant and question else None}

        await self.connections.broadcast_state(room.room_code, snapshot_for)
        if self.event_bus is not None and publish_cluster:
            await self.event_bus.publish("room_changed", room_code=room.room_code)

    async def _broadcast_participant_joined(self, room, user_id, exclude=None):
        participant = room.participants[user_id]
        update = {
            "user_id": participant.user_id,
            "name": participant.name,
            "score": participant.score,
            "answered_count": len(participant.answers),
        }
        count = len(room.participants)
        await self.connections.broadcast_participant_joined(
            room.room_code, update, count, exclude=exclude
        )
        if self.event_bus is not None:
            await self.event_bus.publish(
                "participant_joined", room_code=room.room_code,
                participant=update, participant_count=count,
            )

    def _join(self, room, user):
        user_id, role = self._identity(user)
        if user_id == room.host_id and role == "teacher":
            return user_id
        if role != "student":
            raise LiveQuizError(403, "student_required", "Only students can join a live quiz")
        if user_id in room.participants:
            return user_id
        if room.status == "finished":
            raise LiveQuizError(409, "room_closed", "This live quiz has already ended")
        if len(room.participants) >= self.max_participants:
            raise LiveQuizError(409, "room_full", "This live quiz room is full")
        name = str(user.get("full_name") or user.get("name") or "Student").strip()[:100] or "Student"
        room.participants[user_id] = _Participant(user_id=user_id, name=name)
        return user_id

    async def create_session(self, host: dict, payload):
        host_id, role = self._identity(host)
        if role != "teacher":
            raise LiveQuizError(403, "teacher_required", "Only teachers can create live quizzes")
        if not isinstance(payload, LiveSessionCreate):
            payload = LiveSessionCreate.model_validate(payload)
        await self.cleanup()
        async with self._distributed_lock("cognify:live:rooms:create"):
            async with self._rooms_lock:
                if self.event_bus is not None:
                    room_count = await self.repository.count_rooms(self._now())
                    if room_count >= self.max_rooms:
                        raise LiveQuizError(503, "room_capacity", "Live quiz capacity reached; try again later")
                else:
                    if len(self._rooms) >= self.max_rooms:
                        raise LiveQuizError(503, "room_capacity", "Live quiz capacity reached; try again later")
                alphabet = string.ascii_uppercase + string.digits
                for _ in range(100):
                    code = "".join(secrets.choice(alphabet) for _ in range(6))
                    if await self.repository.load_room(code) is None:
                        break
                else:
                    raise LiveQuizError(503, "room_capacity", "Unable to allocate a room code; try again")
                now = self._now()
                questions = [{**question.model_dump(), "id": uuid4().hex} for question in payload.questions]
                room = _Room(code, host_id, payload.title, questions, now,
                             now + timedelta(seconds=self.room_ttl_seconds))
                await self._persist(room)
                self._rooms[code] = room
        return self._snapshot(room, host_id)

    async def join_session(self, code: str, user: dict):
        user_id, role = self._identity(user)
        async with self._mutate_room(code) as room:
            self._check_alive(room)
            previous = self._document(room)
            joined = role == "student" and user_id not in room.participants
            user_id = self._join(room, user)
            if joined:
                await self._persist(room, previous)
                await self._broadcast_participant_joined(room, user_id)
            return self._snapshot(room, user_id)

    async def connect(self, code: str, user: dict, websocket):
        user_id, role = self._identity(user)
        async with self._mutate_room(code) as room:
            self._check_alive(room)
            previous = self._document(room)
            joined = role == "student" and user_id not in room.participants
            user_id = self._join(room, user)
            if joined:
                await self._persist(room, previous)
            await self.connections.add(room.room_code, user_id, websocket)
            snapshot = self._snapshot(room, user_id)
            try:
                await self.connections.send(websocket, {"type": "state", "session": snapshot})
            except Exception:
                self.connections.remove(room.room_code, user_id, websocket)
                raise
            if joined:
                await self._broadcast_participant_joined(room, user_id, exclude=websocket)
            return snapshot

    async def disconnect(self, code: str, user_id: str, websocket):
        self.connections.remove(self.normalize_code(code), user_id, websocket)

    async def snapshot(self, code: str, user: dict):
        user_id, _ = self._identity(user)
        if self.event_bus is not None:
            room = await self._refresh_room(self.normalize_code(code))
        else:
            room = await self._room(code)
        async with room.lock:
            self._check_alive(room)
            if user_id != room.host_id and user_id not in room.participants:
                raise LiveQuizError(403, "membership_required", "Join this live quiz before viewing its state")
            return self._snapshot(room, user_id)

    async def advance(self, code: str, user: dict):
        async with self._mutate_room(code) as room:
            self._check_alive(room)
            user_id = self._host(room, user)
            if room.status == "finished":
                raise LiveQuizError(409, "room_closed", "This live quiz has already ended")
            previous = self._document(room)
            room.question_index += 1
            if room.question_index >= len(room.questions):
                room.status = "finished"
                room.question_index = len(room.questions) - 1
                room.expires_at = min(room.expires_at, self._now() + timedelta(seconds=self.finished_ttl_seconds))
            else:
                room.status = "active"
                room.question_started_at = self._now()
            await self._persist(room, previous)
            await self._broadcast(room)
            event = ("marks_released" if room.status == "finished" else
                     "quiz_published" if room.question_index == 0 else None)
            result = self._snapshot(room, user_id)
        if event:
            await self._notify(room, event)
        return result

    async def answer(self, code: str, user: dict, question_id: str, answer: int):
        user_id, role = self._identity(user)
        if role != "student":
            raise LiveQuizError(403, "student_required", "Only students can submit answers")
        async with self._mutate_room(code) as room:
            self._check_alive(room)
            participant = room.participants.get(user_id)
            if participant is None:
                raise LiveQuizError(403, "membership_required", "Join this live quiz before answering")
            question = self._question(room)
            if question is None:
                raise LiveQuizError(409, "no_active_question", "There is no active question")
            if question_id != question["id"]:
                raise LiveQuizError(409, "stale_question", "The teacher has advanced to a different question")
            if question_id in participant.answers:
                raise LiveQuizError(409, "already_answered", "You already answered this question")
            deadline = room.question_started_at + timedelta(seconds=question["time_limit_seconds"])
            if self._now() >= deadline:
                raise LiveQuizError(409, "question_expired", "The answer time has expired")
            if isinstance(answer, bool) or not isinstance(answer, int) or not 0 <= answer < len(question["options"]):
                raise LiveQuizError(400, "invalid_answer", "Choose an existing answer option")
            previous = self._document(room)
            participant.answers[question_id] = answer
            if answer == question["correct_answer"]:
                participant.score += 1000
            await self._persist(room, previous)
            await self._broadcast(room)
            return {"type": "answer_accepted", "question_id": question_id, "answer": answer}

    async def end(self, code: str, user: dict):
        async with self._mutate_room(code) as room:
            self._check_alive(room)
            user_id = self._host(room, user)
            if room.status == "finished":
                return self._snapshot(room, user_id)
            previous = self._document(room)
            room.status = "finished"
            room.expires_at = min(room.expires_at, self._now() + timedelta(seconds=self.finished_ttl_seconds))
            await self._persist(room, previous)
            await self._broadcast(room)
            result = self._snapshot(room, user_id)
        await self._notify(room, "marks_released")
        return result
