"""Privacy-minimizing PostHog event capture for beta product metrics (N7)."""

import asyncio
import hashlib
import hmac
import json
import logging
import math
import os
import unicodedata
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from app.core.security import decode_access_token


logger = logging.getLogger(__name__)
_MAX_CAPTURE_BYTES = 64 * 1024
_EVENTS = frozenset({
    "student_signed_up",
    "student_active",
    "practice_test_completed",
    "teacher_dashboard_opened",
})


class ProductAnalytics:
    def __init__(self):
        self.api_key = os.getenv("POSTHOG_PROJECT_API_KEY", "").strip()
        self.host = os.getenv("POSTHOG_HOST", "https://us.i.posthog.com").strip().rstrip("/")
        self.id_hash_key = os.getenv("ANALYTICS_ID_HASH_KEY", "").strip()
        self.enabled = os.getenv("ANALYTICS_ENABLED", "false").strip().lower() in {
            "1", "true", "yes",
        }

    @property
    def is_configured(self):
        try:
            parsed = urlsplit(self.host)
            port = parsed.port
        except ValueError:
            return False
        return bool(
            self.enabled and self.api_key and len(self.id_hash_key) >= 32
            and parsed.scheme == "https" and parsed.hostname
            and (port is None or port > 0)
            and not parsed.username and not parsed.password
            and not parsed.query and not parsed.fragment
        )

    def hash_user_id(self, user_id):
        return self._hash("user", user_id)

    def hash_topic(self, topic):
        normalized = _normalize_topic(topic)
        return self._hash("topic", normalized) if normalized else None

    def _hash(self, kind, value):
        if not isinstance(value, str) or not value:
            return None
        return hmac.new(
            self.id_hash_key.encode("utf-8"),
            f"{kind}:{value}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    async def capture(self, event, user_id, properties=None):
        if not self.is_configured or event not in _EVENTS:
            return False
        distinct_id = self.hash_user_id(user_id)
        if distinct_id is None:
            return False
        safe_properties = {
            "$geoip_disable": True,
            "$process_person_profile": False,
        }
        if event == "practice_test_completed":
            properties = properties or {}
            topic_key = properties.get("topic_key")
            score = properties.get("score_percent")
            attempt = properties.get("attempt_number")
            if (not isinstance(topic_key, str) or len(topic_key) != 64
                    or not isinstance(score, (int, float)) or not math.isfinite(score)
                    or not 0 <= score <= 100
                    or not isinstance(attempt, int) or attempt < 1):
                return False
            safe_properties.update({
                "topic_key": topic_key,
                "score_percent": round(float(score), 2),
                "attempt_number": attempt,
            })
        payload = {
            "api_key": self.api_key,
            "event": event,
            "distinct_id": distinct_id,
            "properties": safe_properties,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        await asyncio.to_thread(self._send, payload)
        return True

    def _send(self, payload):
        request = Request(
            f"{self.host}/capture/",
            data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=3) as response:
            if response.status < 200 or response.status >= 300:
                raise HTTPError(request.full_url, response.status, "PostHog capture failed", response.headers, None)


class ProductAnalyticsMiddleware:
    def __init__(self, app, analytics=None):
        self.app = app
        self.analytics = analytics or ProductAnalytics()

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        method = scope.get("method")
        path = scope.get("path", "").rstrip("/")
        if not _is_tracked_request(method, path):
            await self.app(scope, receive, send)
            return

        request_body = bytearray()
        response_body = bytearray()
        response_status = None
        request_ok = True
        response_ok = True
        completed = False

        async def capture_request():
            nonlocal request_ok
            message = await receive()
            if path == "/api/exams/submit" and message["type"] == "http.request":
                chunk = message.get("body", b"")
                if len(request_body) + len(chunk) > _MAX_CAPTURE_BYTES:
                    request_ok = False
                    request_body.clear()
                elif request_ok:
                    request_body.extend(chunk)
            return message

        async def capture_response(message):
            nonlocal response_status, response_ok, completed
            if message["type"] == "http.response.start":
                response_status = message["status"]
            elif message["type"] == "http.response.body" and response_status is not None:
                chunk = message.get("body", b"")
                captures_json = path in {"/api/auth/signup", "/api/auth/signin"}
                if not captures_json:
                    completed = not message.get("more_body", False)
                elif len(response_body) + len(chunk) > _MAX_CAPTURE_BYTES:
                    response_ok = False
                    response_body.clear()
                elif response_ok:
                    response_body.extend(chunk)
                    completed = not message.get("more_body", False)
            await send(message)

        try:
            await self.app(scope, capture_request, capture_response)
        except Exception:
            request_body.clear()
            response_body.clear()
            raise
        try:
            if (not completed or response_status is None or not 200 <= response_status < 300
                    or not request_ok or not response_ok):
                return
            if not getattr(self.analytics, "is_configured", True):
                return
            await self._track(scope, method, path, request_body, response_body)
        except Exception as exc:
            logger.warning("Product analytics capture failed (%s)", type(exc).__name__)
        finally:
            request_body.clear()
            response_body.clear()

    async def _track(self, scope, method, path, request_body, response_body):
        if path == "/api/auth/me" and method == "GET":
            user = await self._authenticated_user(scope)
            if user and user.get("role") == "student":
                await self.analytics.capture("student_active", user["id"])
            return
        if path == "/api/assignments/dashboard" and method == "GET":
            user = await self._dashboard_teacher(scope)
            if user:
                await self.analytics.capture("teacher_dashboard_opened", user["id"])
            return
        if path == "/api/exams/submit" and method == "POST":
            await self._practice_test_completed(scope, request_body)
            return
        response = _json_object(response_body)
        if response is None:
            return
        if path == "/api/auth/signup" and method == "POST":
            if response.get("role") == "student":
                await self.analytics.capture("student_signed_up", response.get("user_id"))
            return
        if path == "/api/auth/signin" and method == "POST":
            if response.get("role") == "student":
                await self.analytics.capture("student_active", response.get("user_id"))

    async def _dashboard_teacher(self, scope):
        user = await self._authenticated_user(scope)
        if user and user.get("role") == "teacher":
            return user
        return None

    async def _authenticated_user(self, scope):
        authorization = _header(scope, b"authorization")
        scheme, separator, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not separator:
            return None
        payload = decode_access_token(token)
        user_id = payload.get("sub") if isinstance(payload, dict) else None
        if not isinstance(user_id, str) or not user_id:
            return None
        store = scope["app"].state.data_store
        user = await store.get_user(user_id)
        if not isinstance(user, dict) or user.get("is_active", True) is False:
            return None
        return {"id": user_id, "role": user.get("role")}

    async def _practice_test_completed(self, scope, request_body):
        request = _json_object(request_body)
        exam_id = request.get("exam_id") if request else None
        if not isinstance(exam_id, str):
            return
        store = scope["app"].state.data_store
        exam = await store.get_exam(exam_id)
        if (not isinstance(exam, dict) or not exam.get("submitted")
                or exam.get("status") != "completed"):
            return
        user_id = exam.get("user_id")
        topic = _normalize_topic(exam.get("topic"))
        score = exam.get("score")
        if (not isinstance(user_id, str) or not topic
                or not isinstance(score, (int, float)) or not math.isfinite(score)):
            return
        exams = await store.get_user_exams(user_id)
        attempt_number = sum(
            1 for item in exams
            if isinstance(item, dict)
            and item.get("submitted")
            and item.get("status") == "completed"
            and _normalize_topic(item.get("topic")) == topic
        )
        await self.analytics.capture(
            "practice_test_completed",
            user_id,
            {
                "topic_key": self.analytics.hash_topic(topic),
                "score_percent": min(100, max(0, float(score))),
                "attempt_number": max(1, attempt_number),
            },
        )


def _is_tracked_request(method, path):
    return (
        (method == "POST" and path in {"/api/auth/signup", "/api/auth/signin", "/api/exams/submit"})
        or (method == "GET" and path in {
            "/api/auth/me", "/api/assignments/dashboard",
        })
    )


def _json_object(body):
    try:
        value = json.loads(body)
    except (ValueError, UnicodeDecodeError, RecursionError):
        return None
    return value if isinstance(value, dict) else None


def _header(scope, name):
    return next(
        (value.decode("latin-1") for key, value in scope.get("headers", []) if key.lower() == name),
        "",
    )


def _normalize_topic(topic):
    if not isinstance(topic, str):
        return None
    normalized = unicodedata.normalize("NFKC", topic).casefold().strip()
    return normalized if 0 < len(normalized) <= 256 else None
