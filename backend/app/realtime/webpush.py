"""VAPID-backed browser push delivery and per-user subscription storage."""

import asyncio
import base64
import hashlib
import json
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from pymongo.errors import DuplicateKeyError


logger = logging.getLogger(__name__)
_ALLOWED_PUSH_HOSTS = (
    "fcm.googleapis.com",
    "push.services.mozilla.com",
    "notify.windows.com",
    "push.apple.com",
)
_MAX_SUBSCRIPTIONS_PER_USER = 10
_MAX_DELIVERY_SUBSCRIPTIONS = 5000


class PushConfigurationError(RuntimeError):
    pass


class PushSubscriptionError(RuntimeError):
    def __init__(self, status_code, code, message):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


class SubscriptionKeys(BaseModel):
    model_config = ConfigDict(extra="forbid")

    p256dh: str = Field(min_length=20, max_length=200)
    auth: str = Field(min_length=16, max_length=100)

    @field_validator("p256dh")
    @classmethod
    def validate_public_key(cls, value):
        decoded = _decode_key(value)
        if len(decoded) != 65 or decoded[0] != 4:
            raise ValueError("Invalid browser public key.")
        return value

    @field_validator("auth")
    @classmethod
    def validate_auth_secret(cls, value):
        if len(_decode_key(value)) != 16:
            raise ValueError("Invalid browser authentication secret.")
        return value


def _decode_key(value):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise ValueError("Push keys must use base64url encoding.")
    try:
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except Exception as exc:
        raise ValueError("Push key encoding is invalid.") from exc


def _validate_endpoint(value):
    parsed = urlsplit(value)
    host = (parsed.hostname or "").lower().rstrip(".")
    allowed = any(host == suffix or host.endswith(f".{suffix}") for suffix in _ALLOWED_PUSH_HOSTS)
    if (parsed.scheme != "https" or not allowed or parsed.username or parsed.password
            or parsed.port not in (None, 443) or not parsed.path.startswith("/")
            or parsed.fragment):
        raise ValueError("Push endpoint must use an approved HTTPS push service.")
    return value


class PushSubscriptionRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    endpoint: str = Field(min_length=1, max_length=4096)
    keys: SubscriptionKeys

    @field_validator("endpoint")
    @classmethod
    def validate_endpoint(cls, value):
        return _validate_endpoint(value)


class PushSubscriptionDeleteRequest(BaseModel):
    endpoint: str = Field(min_length=1, max_length=4096)

    @field_validator("endpoint")
    @classmethod
    def validate_endpoint(cls, value):
        return _validate_endpoint(value)


@dataclass(frozen=True)
class WebPushConfig:
    public_key: str | None
    private_key_path: str | None
    subject: str | None

    @classmethod
    def from_environment(cls):
        return cls(
            public_key=os.getenv("VAPID_PUBLIC_KEY") or None,
            private_key_path=os.getenv("VAPID_PRIVATE_KEY_PATH") or None,
            subject=os.getenv("VAPID_SUBJECT") or None,
        )

    @property
    def is_configured(self):
        if (not self.public_key or not self.private_key_path or not self.subject
                or not (self.subject.startswith("mailto:") or self.subject.startswith("https://"))):
            return False
        try:
            public_key = _decode_key(self.public_key)
        except ValueError:
            return False
        return len(public_key) == 65 and public_key[0] == 4


class WebPushService:
    def __init__(self, database, config=None, *, clock=None):
        self.collection = database["web_push_subscriptions"]
        self.config = config or WebPushConfig.from_environment()
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._initialized = False
        self._initialize_lock = asyncio.Lock()
        self._warned_unconfigured = False

    async def initialize(self):
        async with self._initialize_lock:
            if self._initialized:
                return
            await self.collection.create_index("user_id", name="web_push_user")
            self._initialized = True

    async def subscribe(self, user_id, payload):
        if not self.config.is_configured:
            raise PushConfigurationError("Web Push is not configured.")
        subscription = (
            payload.model_dump() if isinstance(payload, PushSubscriptionRequest)
            else PushSubscriptionRequest.model_validate(payload).model_dump()
        )
        endpoint = subscription["endpoint"]
        endpoint_id = hashlib.sha256(endpoint.encode("utf-8")).hexdigest()
        await self.initialize()
        existing = await self.collection.find_one({"_id": endpoint_id}, {"user_id": 1})
        if existing and existing.get("user_id") != user_id:
            raise PushSubscriptionError(409, "subscription_in_use", "This browser subscription is already registered.")
        if not existing and await self.collection.count_documents({"user_id": user_id}) >= _MAX_SUBSCRIPTIONS_PER_USER:
            raise PushSubscriptionError(429, "subscription_limit", "Too many browser subscriptions are registered.")
        now = self.clock()
        record = {
            "user_id": user_id,
            "endpoint": endpoint,
            "keys": subscription["keys"],
            "updated_at": now,
        }
        try:
            await self.collection.update_one(
                {"_id": endpoint_id, "user_id": user_id},
                {"$set": record, "$setOnInsert": {"created_at": now}},
                upsert=True,
            )
        except DuplicateKeyError as exc:
            raise PushSubscriptionError(
                409, "subscription_in_use", "This browser subscription is already registered."
            ) from exc

    async def unsubscribe(self, user_id, endpoint):
        try:
            request = PushSubscriptionDeleteRequest.model_validate({"endpoint": endpoint})
        except ValidationError as exc:
            raise PushSubscriptionError(422, "invalid_subscription", "Push endpoint is invalid.") from exc
        endpoint_id = hashlib.sha256(request.endpoint.encode("utf-8")).hexdigest()
        await self.initialize()
        result = await self.collection.delete_one({"_id": endpoint_id, "user_id": user_id})
        return result.deleted_count == 1

    async def delete_user_subscriptions(self, user_id):
        await self.initialize()
        result = await self.collection.delete_many({"user_id": user_id})
        return result.deleted_count

    async def send_to_users(self, recipient_ids, notification):
        if not self.config.is_configured:
            if not self._warned_unconfigured:
                logger.warning("Web Push delivery skipped because VAPID settings are incomplete")
                self._warned_unconfigured = True
            return {"sent": 0, "expired": 0, "failed": 0}
        await self.initialize()
        records = await self.collection.find(
            {"user_id": {"$in": list(recipient_ids)}}
        ).to_list(length=_MAX_DELIVERY_SUBSCRIPTIONS)
        payload = json.dumps({
            "title": notification["title"],
            "body": notification["message"],
            "event": notification["event"],
            "url": "/dashboard",
        }, separators=(",", ":"))
        semaphore = asyncio.Semaphore(20)
        counts = {"sent": 0, "expired": 0, "failed": 0}

        async def deliver(record):
            async with semaphore:
                try:
                    await asyncio.to_thread(self._send_sync, record, payload)
                    counts["sent"] += 1
                except Exception as exc:
                    response = getattr(exc, "response", None)
                    status_code = getattr(response, "status_code", None)
                    if status_code in (404, 410):
                        await self.collection.delete_one({"_id": record["_id"]})
                        counts["expired"] += 1
                    else:
                        counts["failed"] += 1
                        logger.warning("Web Push delivery failed (%s)", type(exc).__name__)

        await asyncio.gather(*(deliver(record) for record in records))
        if len(records) == _MAX_DELIVERY_SUBSCRIPTIONS:
            logger.warning("Web Push fan-out reached its 5000-subscription limit")
        return counts

    def _send_sync(self, record, payload):
        from pywebpush import webpush

        webpush(
            subscription_info={
                "endpoint": record["endpoint"],
                "keys": record["keys"],
            },
            data=payload,
            vapid_private_key=self.config.private_key_path,
            vapid_claims={"sub": self.config.subject},
            timeout=10,
            ttl=86400,
        )
