"""Bounded WebSocket fan-out and durable private notifications."""

import asyncio
import json
import logging
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable
from uuid import uuid4

from .models import LiveQuizError


logger = logging.getLogger(__name__)


class RedisEventBus:
    """Fan out state-change events to WebSocket connections on other workers."""

    CHANNEL = "cognify:realtime:events"

    def __init__(self, client):
        self.client = client
        self.instance_id = uuid4().hex
        self._pubsub = None
        self._task = None
        self._handler = None
        self._start_lock = asyncio.Lock()
        self._dispatches = set()

    async def start(self, handler):
        async with self._start_lock:
            if self._task is not None and not self._task.done():
                return
            self._handler = handler
            self._pubsub = self.client.pubsub()
            await self._pubsub.subscribe(self.CHANNEL)
            self._task = asyncio.create_task(self._listen())

    async def publish(self, event, **payload):
        if self._task is None or self._task.done():
            raise LiveQuizError(503, "realtime_unavailable", "Shared real-time delivery is unavailable.")
        message = {"origin": self.instance_id, "event": event, **payload}
        try:
            await self.client.publish(self.CHANNEL, json.dumps(message, separators=(",", ":")))
        except Exception as exc:
            logger.warning("Redis real-time publish failed (%s)", type(exc).__name__)
            raise LiveQuizError(503, "realtime_unavailable", "Shared real-time delivery is unavailable.") from exc

    async def _dispatch(self, message):
        try:
            await self._handler(message)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Redis real-time event handling failed (%s)", type(exc).__name__)

    async def _listen(self):
        while True:
            try:
                async for message in self._pubsub.listen():
                    if message.get("type") != "message":
                        continue
                    try:
                        payload = json.loads(message.get("data", ""))
                    except (TypeError, ValueError):
                        logger.warning("Ignoring malformed Redis real-time event")
                        continue
                    if (not isinstance(payload, dict) or payload.get("origin") == self.instance_id
                            or not isinstance(payload.get("event"), str)):
                        continue
                    task = asyncio.create_task(self._dispatch(payload))
                    self._dispatches.add(task)
                    task.add_done_callback(self._dispatches.discard)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("Redis real-time subscription interrupted (%s)", type(exc).__name__)
                await asyncio.sleep(1)
                try:
                    await self._pubsub.subscribe(self.CHANNEL)
                except Exception as subscribe_exc:
                    logger.warning("Redis real-time resubscribe failed (%s)", type(subscribe_exc).__name__)

    async def close(self):
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None
        if self._dispatches:
            await asyncio.gather(*self._dispatches, return_exceptions=True)
            self._dispatches.clear()
        if self._pubsub is not None:
            await self._pubsub.aclose()
            self._pubsub = None

@dataclass
class _Connection:
    websocket: Any
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def send(self, message: dict, timeout: float):
        async def deliver():
            async with self.lock:
                await self.websocket.send_json(message)

        await asyncio.wait_for(deliver(), timeout)


async def _close(websocket, code=1013):
    try:
        await asyncio.wait_for(websocket.close(code=code), 0.1)
    except Exception:
        pass


class LiveConnectionManager:
    """At most four live connections per authenticated user per room."""

    def __init__(self, send_timeout: float = 0.5):
        self.send_timeout = send_timeout
        self._rooms: dict[str, dict[str, dict[int, _Connection]]] = {}
        self._sockets: dict[int, _Connection] = {}

    async def add(self, room_code: str, user_id: str, websocket):
        room = self._rooms.setdefault(room_code, {})
        user_connections = room.setdefault(user_id, {})
        if id(websocket) in user_connections:
            return
        previous = None
        if len(user_connections) >= 4:
            oldest_id = next(iter(user_connections))
            previous = user_connections.pop(oldest_id)
            self._sockets.pop(oldest_id, None)
        connection = _Connection(websocket)
        user_connections[id(websocket)] = connection
        self._sockets[id(websocket)] = connection
        if previous:
            await _close(previous.websocket, code=4001)

    async def send(self, websocket, payload: dict):
        """Serialize endpoint replies with state broadcasts on the same socket."""
        connection = self._sockets.get(id(websocket)) or _Connection(websocket)
        await connection.send(payload, self.send_timeout)

    def remove(self, room_code: str, user_id: str, websocket):
        room = self._rooms.get(room_code)
        if not room:
            return
        user_connections = room.get(user_id, {})
        connection = user_connections.get(id(websocket))
        if connection and connection.websocket is websocket:
            user_connections.pop(id(websocket), None)
            self._sockets.pop(id(websocket), None)
        if not user_connections:
            room.pop(user_id, None)
        if not room:
            self._rooms.pop(room_code, None)

    async def broadcast_state(self, room_code: str, snapshot_for: Callable[[str], dict]):
        """Send concurrently so a slow peer cannot delay every other participant."""
        connections = [(user_id, connection)
                       for user_id, user_connections in self._rooms.get(room_code, {}).items()
                       for connection in user_connections.values()]

        async def send(user_id, connection):
            try:
                await connection.send({"type": "state", "session": snapshot_for(user_id)}, self.send_timeout)
            except Exception:
                self.remove(room_code, user_id, connection.websocket)
                await _close(connection.websocket)

        await asyncio.gather(*(send(user_id, connection) for user_id, connection in connections))

    async def broadcast_participant_joined(self, room_code: str, participant: dict,
                                           participant_count: int, exclude=None):
        """Send a small join delta instead of rebroadcasting every full leaderboard."""
        connections = [(user_id, connection)
                       for user_id, user_connections in self._rooms.get(room_code, {}).items()
                       for connection in user_connections.values()
                       if connection.websocket is not exclude]
        message = {
            "type": "participant_joined",
            "participant": dict(participant),
            "participant_count": participant_count,
        }

        async def send(user_id, connection):
            try:
                await connection.send(message, self.send_timeout)
            except Exception:
                self.remove(room_code, user_id, connection.websocket)
                await _close(connection.websocket)

        await asyncio.gather(*(send(user_id, connection) for user_id, connection in connections))

    async def close_room(self, room_code: str):
        connections = [connection for user_connections in self._rooms.pop(room_code, {}).values()
                       for connection in user_connections.values()]
        for connection in connections:
            self._sockets.pop(id(connection.websocket), None)
        await asyncio.gather(*(_close(connection.websocket, code=4004) for connection in connections))


class NotificationBroker:
    """Server-published, user-targeted events with bounded reconnect replay.

    Integrating services must derive recipient IDs from their own authorization
    rules before calling publish. There is intentionally no client publish API.
    Redis optionally fans out private events to sockets on other workers.
    """

    EVENTS = frozenset({"quiz_published", "assignment_created", "marks_released"})

    def __init__(self, max_users=5000, history_size=50, send_timeout=0.5, repository=None,
                 event_bus=None, ensure_started=None, push_service=None):
        if max_users < 1 or history_size < 1:
            raise ValueError("Notification limits must be positive")
        self.max_users = max_users
        self.history_size = history_size
        self.send_timeout = send_timeout
        self.repository = repository
        self.event_bus = event_bus
        self.ensure_started = ensure_started
        self.push_service = push_service
        self._history: OrderedDict[str, deque] = OrderedDict()
        self._connections: dict[str, dict[int, _Connection]] = {}
        self._sockets: dict[int, _Connection] = {}
        self._lock = asyncio.Lock()

    def recent(self, user_id: str):
        return [dict(item) for item in self._history.get(user_id, ())]

    def _remember(self, user_id, history):
        if user_id not in self._history and len(self._history) >= self.max_users:
            self._history.popitem(last=False)
        self._history[user_id] = deque((dict(item) for item in history), maxlen=self.history_size)
        self._history.move_to_end(user_id)

    async def _load_history(self, user_id):
        if self.repository is not None:
            try:
                await self.repository.initialize()
                self._remember(user_id, await self.repository.load_notifications(user_id, self.history_size))
            except Exception as exc:
                raise LiveQuizError(503, "storage_unavailable", "Class updates are unavailable. Please retry.") from exc
        return self.recent(user_id)

    async def recent_history(self, user_id):
        if self.ensure_started is not None:
            await self.ensure_started()
        async with self._lock:
            return await self._load_history(user_id)

    async def delete_user_data(self, user_id: str):
        """Erase persisted notifications and push subscriptions for a deleted account."""
        if self.ensure_started is not None:
            await self.ensure_started()
        async with self._lock:
            if self.repository is not None:
                try:
                    await self.repository.initialize()
                    await self.repository.delete_notifications(user_id)
                except Exception as exc:
                    raise LiveQuizError(503, "storage_unavailable", "Account notifications could not be removed.") from exc
            self._history.pop(user_id, None)
            connections = list(self._connections.pop(user_id, {}).values())
            for connection in connections:
                self._sockets.pop(id(connection.websocket), None)
            if self.push_service is not None:
                await self.push_service.delete_user_subscriptions(user_id)
            if self.event_bus is not None:
                await self.event_bus.publish("notification_user_deleted", user_id=user_id)
        await asyncio.gather(*(_close(connection.websocket, code=4001) for connection in connections))

    async def forget_remote_user(self, user_id: str):
        """Clear this worker's in-memory notification state after a remote deletion."""
        async with self._lock:
            self._history.pop(user_id, None)
            connections = list(self._connections.pop(user_id, {}).values())
            for connection in connections:
                self._sockets.pop(id(connection.websocket), None)
        await asyncio.gather(*(_close(connection.websocket, code=4001) for connection in connections))

    async def dismiss(self, user_id, notification_ids):
        if self.ensure_started is not None:
            await self.ensure_started()
        async with self._lock:
            if self.repository is not None:
                try:
                    await self.repository.initialize()
                    history = await self.repository.dismiss_notifications(user_id, notification_ids)
                except Exception as exc:
                    raise LiveQuizError(503, "storage_unavailable", "Class updates could not be cleared. Please retry.") from exc
            else:
                dismissed = set(notification_ids or ())
                history = [item for item in self.recent(user_id)
                           if notification_ids is not None and item["id"] not in dismissed]
            self._remember(user_id, history)

            async def send(connection):
                try:
                    await connection.send({"type": "notifications", "notifications": history}, self.send_timeout)
                except Exception:
                    self.unsubscribe(user_id, connection.websocket)
                    await _close(connection.websocket)

            await asyncio.gather(*(send(connection) for connection in list(self._connections.get(user_id, {}).values())))
            if self.event_bus is not None:
                await self.event_bus.publish("notification_dismissed", user_id=user_id)
            return self.recent(user_id)

    async def subscribe(self, user_id: str, websocket):
        if self.ensure_started is not None:
            await self.ensure_started()
        async with self._lock:
            await self._load_history(user_id)
            if user_id not in self._connections and len(self._connections) >= self.max_users:
                raise LiveQuizError(503, "notification_capacity", "Notification connections are full; try again later")
            user_connections = self._connections.setdefault(user_id, {})
            if id(websocket) in user_connections:
                return
            previous = None
            if len(user_connections) >= 4:
                oldest_id = next(iter(user_connections))
                previous = user_connections.pop(oldest_id)
                self._sockets.pop(oldest_id, None)
            connection = _Connection(websocket)
            user_connections[id(websocket)] = connection
            self._sockets[id(websocket)] = connection
            if previous:
                await _close(previous.websocket, code=4001)
            try:
                for notification in self.recent(user_id):
                    await connection.send({"type": "notification", "notification": notification}, self.send_timeout)
            except Exception:
                self.unsubscribe(user_id, websocket)
                await _close(websocket)

    def unsubscribe(self, user_id: str, websocket):
        user_connections = self._connections.get(user_id, {})
        connection = user_connections.get(id(websocket))
        if connection and connection.websocket is websocket:
            user_connections.pop(id(websocket), None)
            self._sockets.pop(id(websocket), None)
        if not user_connections:
            self._connections.pop(user_id, None)

    async def send(self, websocket, payload: dict):
        connection = self._sockets.get(id(websocket)) or _Connection(websocket)
        await connection.send(payload, self.send_timeout)

    async def publish(self, recipient_ids, event: str, title: str, message: str, room_code=None):
        if self.ensure_started is not None:
            await self.ensure_started()
        if event not in self.EVENTS:
            raise LiveQuizError(400, "invalid_notification", "Unsupported notification event")
        if not isinstance(title, str) or not title.strip() or len(title) > 150:
            raise LiveQuizError(400, "invalid_notification", "Notification title must be 1 to 150 characters")
        if not isinstance(message, str) or not message.strip() or len(message) > 1000:
            raise LiveQuizError(400, "invalid_notification", "Notification message must be 1 to 1000 characters")
        if not isinstance(recipient_ids, (list, tuple, set, frozenset)):
            raise LiveQuizError(400, "invalid_recipients", "Recipient IDs must be a list")
        if len(recipient_ids) > 500 or any(not isinstance(item, str) or not item or len(item) > 200 for item in recipient_ids):
            raise LiveQuizError(400, "invalid_recipients", "Provide at most 500 valid recipient IDs")
        recipients = list(dict.fromkeys(recipient_ids))
        if room_code is not None and (not isinstance(room_code, str) or len(room_code) != 6 or not room_code.isascii() or not room_code.isalnum()):
            raise LiveQuizError(400, "invalid_room_code", "Notification room code must have 6 letters or digits")
        notification = {
            "id": uuid4().hex,
            "event": event,
            "title": title.strip(),
            "message": message.strip(),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        if room_code is not None:
            notification["room_code"] = room_code

        async with self._lock:
            if self.repository is not None:
                try:
                    await self.repository.initialize()
                    await self.repository.save_notification(recipients, notification, self.history_size)
                except Exception as exc:
                    raise LiveQuizError(503, "storage_unavailable", "Class update could not be saved. Please retry.") from exc
            for user_id in recipients:
                if user_id not in self._history:
                    if len(self._history) >= self.max_users:
                        self._history.popitem(last=False)
                    self._history[user_id] = deque(maxlen=self.history_size)
                self._history.move_to_end(user_id)
                self._history[user_id].append(dict(notification))

            await self._deliver(recipients, notification)
            if self.event_bus is not None:
                await asyncio.gather(*(
                    self.event_bus.publish("notification", user_id=user_id, notification=notification)
                    for user_id in recipients
                ))
            await self._send_push(recipients, notification)
        return dict(notification)

    async def deliver_remote(self, user_id, notification):
        await self._deliver([user_id], notification)

    async def refresh_remote_history(self, user_id):
        async with self._lock:
            history = await self._load_history(user_id)

            async def send(connection):
                try:
                    await connection.send({"type": "notifications", "notifications": history}, self.send_timeout)
                except Exception:
                    self.unsubscribe(user_id, connection.websocket)
                    await _close(connection.websocket)

            await asyncio.gather(*(send(connection) for connection in list(self._connections.get(user_id, {}).values())))

    async def _deliver(self, recipient_ids, notification):
        async def send(user_id, connection):
            try:
                await connection.send({"type": "notification", "notification": notification}, self.send_timeout)
            except Exception:
                self.unsubscribe(user_id, connection.websocket)
                await _close(connection.websocket)

        await asyncio.gather(*(send(user_id, connection) for user_id in recipient_ids
                               for connection in list(self._connections.get(user_id, {}).values())))

    async def _send_push(self, recipients, notification):
        if self.push_service is not None:
            try:
                await self.push_service.send_to_users(recipients, notification)
            except Exception as exc:
                logger.warning("Web Push fan-out failed (%s)", type(exc).__name__)
