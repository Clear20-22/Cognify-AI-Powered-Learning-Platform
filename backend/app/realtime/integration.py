"""Observe authorized assignment responses through public datastore contracts.

The assignment module retains ownership of validation and access checks. This
adapter publishes only after a successful response and reloads saved entities;
request bodies and client-provided recipient lists are never trusted (FR-RT-07).
"""

import asyncio
import json
import logging
import re

from starlette.requests import HTTPConnection

from app.services.email_service import EmailDeliveryError, EmailService

logger = logging.getLogger(__name__)
_GRADE_PATH = re.compile(r"^/api/assignments/([^/]+)/submissions/([^/]+)/grade$")
# Grade responses contain up to 20,000 answer and 5,000 feedback characters.
# Four-byte UTF-8 characters must fit while the observer remains bounded.
_MAX_RESPONSE_BYTES = 256 * 1024
_LEGACY_USER_LIMIT = 100000


def _identifier(record):
    value = record.get("id") or record.get("_id") if isinstance(record, dict) else None
    return value if isinstance(value, str) and 0 < len(value) <= 200 else None


def _eligible_account(user, *, legacy=False):
    if not isinstance(user, dict) or not user.get("is_active", True):
        return False
    roles = {"student"} if legacy else {"student", "teacher"}
    return user.get("role", "student") in roles


class RealtimeNotificationMiddleware:
    """Bridge successful assignment/grade APIs without editing their modules.

    ``service_factory`` is the existing ``get_live_service(HTTPConnection)``.
    Legacy unlinked assignments use the public repository's bounded list-users
    contract (at most 100,000 accounts); classroom recipients have no such cap.
    A notification failure never changes an already-saved assignment response.
    """

    def __init__(self, app, *, service_factory, email_service_factory=None):
        self.app = app
        self.service_factory = service_factory
        self.email_service_factory = email_service_factory or self._email_service

    @staticmethod
    def _email_service(connection):
        service = getattr(connection.app.state, "email_service", None)
        if service is None:
            try:
                service = EmailService()
            except ValueError as exc:
                raise EmailDeliveryError("smtp_not_configured", "SMTP settings are invalid.") from exc
            connection.app.state.email_service = service
        return service

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "").rstrip("/")
        create = scope.get("method") == "POST" and path == "/api/assignments"
        grade = _GRADE_PATH.fullmatch(path) if scope.get("method") == "PATCH" else None
        if not create and grade is None:
            await self.app(scope, receive, send)
            return

        capture = False
        completed = False
        body = bytearray()

        async def observe(message):
            nonlocal capture, completed
            if message["type"] == "http.response.start":
                content_type = dict(message.get("headers", ())).get(b"content-type", b"")
                capture = 200 <= message["status"] < 300 and b"application/json" in content_type.lower()
            elif message["type"] == "http.response.body" and capture:
                chunk = message.get("body", b"")
                if len(body) + len(chunk) > _MAX_RESPONSE_BYTES:
                    capture = False
                    body.clear()
                else:
                    body.extend(chunk)
                    completed = not message.get("more_body", False)
            await send(message)

        await self.app(scope, receive, observe)
        if not capture or not completed:
            return
        try:
            payload = json.loads(body)
        except (ValueError, UnicodeDecodeError):
            logger.warning("Live notification source returned invalid JSON")
            return
        if not isinstance(payload, dict):
            return
        try:
            connection = HTTPConnection(scope)
            store = connection.app.state.data_store
            if create:
                await self._assignment_created(connection, store, payload)
            else:
                await self._marks_released(connection, store, grade.groups(), payload)
        except Exception as exc:
            # Database/network exceptions may contain credentials or private data.
            logger.warning("Live notification integration failed (%s)", type(exc).__name__)

    async def _publish(self, connection, recipients, **notification):
        recipients = list(dict.fromkeys(recipients))
        if not recipients:
            return
        broker = self.service_factory(connection).notifications
        for start in range(0, len(recipients), 500):
            await broker.publish(recipient_ids=recipients[start:start + 500], **notification)

    async def _assignment_created(self, connection, store, payload):
        assignment_id = _identifier(payload)
        if assignment_id is None:
            return
        assignment = await store.get_assignment(assignment_id)
        if _identifier(assignment) != assignment_id:
            return
        owner_id = assignment.get("teacher_id")
        classroom_id = assignment.get("classroom_id")
        if classroom_id:
            classroom = await store.get_classroom(classroom_id)
            if not classroom:
                return
            member_ids = list(dict.fromkeys(
                user_id for user_id in classroom.get("student_ids", [])
                if isinstance(user_id, str) and 0 < len(user_id) <= 200 and user_id != owner_id
            ))
            recipients = []
            for start in range(0, len(member_ids), 500):
                batch = member_ids[start:start + 500]
                accounts = await asyncio.gather(*(store.get_user(user_id) for user_id in batch))
                recipients.extend(user_id for user_id, user in zip(batch, accounts) if _eligible_account(user))
        else:
            accounts = await store.list_users(limit=_LEGACY_USER_LIMIT)
            if len(accounts) >= _LEGACY_USER_LIMIT:
                logger.warning("Legacy assignment notification user-list limit reached")
            recipients = [user_id for user in accounts
                          if _eligible_account(user, legacy=True)
                          and (user_id := _identifier(user)) is not None and user_id != owner_id]
        await self._publish(
            connection, recipients, event="assignment_created", title="New assignment",
            message="A new assignment is available. Open assignments to view it.",
        )

    async def _marks_released(self, connection, store, path_ids, payload):
        assignment_id, submission_id = path_ids
        if (_identifier(payload) != submission_id
                or payload.get("assignment_id") != assignment_id
                or payload.get("status") != "graded"):
            return
        submission = await store.get_submission(submission_id)
        if (not submission or _identifier(submission) != submission_id
                or submission.get("assignment_id") != assignment_id
                or submission.get("status") != "graded"):
            return
        assignment = await store.get_assignment(assignment_id)
        if _identifier(assignment) != assignment_id:
            return
        student_id = submission.get("student_id")
        if not isinstance(student_id, str) or not 0 < len(student_id) <= 200:
            return
        student = await store.get_user(student_id)
        if not _eligible_account(student):
            return
        classroom_id = assignment.get("classroom_id")
        if classroom_id:
            classroom = await store.get_classroom(classroom_id)
            if not classroom or student_id not in classroom.get("student_ids", []):
                return
        try:
            await self._publish(
                connection, [student_id], event="marks_released", title="Marks released",
                message="Your assignment has been graded. Open assignments to view your result.",
            )
        except Exception as exc:
            logger.warning("Marks-release live notification failed (%s)", type(exc).__name__)

        email = student.get("email")
        if not isinstance(email, str) or not email.strip():
            logger.warning("Marks-release email skipped because the student has no email address")
            return
        try:
            await self.email_service_factory(connection).send(
                email,
                "Your assignment has been graded",
                f'"{str(assignment.get("title") or "Your assignment")[:150]}" has been graded. '
                "Sign in to Cognify to view your marks and feedback.",
            )
        except EmailDeliveryError as exc:
            logger.warning("Marks-release email delivery failed (%s)", exc.code)
