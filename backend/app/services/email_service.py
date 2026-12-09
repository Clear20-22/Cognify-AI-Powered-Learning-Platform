"""SMTP delivery for assignment reminder and grading notifications (N5)."""

import asyncio
import logging
import os
import smtplib
import ssl
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from email_validator import EmailNotValidError, validate_email
from pymongo.errors import DuplicateKeyError


logger = logging.getLogger(__name__)
REMINDER_LEDGER_RETENTION_SECONDS = 90 * 24 * 60 * 60


class EmailDeliveryError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class SMTPConfig:
    host: str | None
    port: int
    sender: str | None
    username: str | None
    password: str | None
    starttls: bool
    use_ssl: bool
    timeout: float

    @classmethod
    def from_environment(cls):
        # Reuse the SMTP names already used by verification and password reset.
        # The longer aliases remain supported for existing N5 deployments.
        starttls_value = os.getenv("SMTP_STARTTLS", os.getenv("SMTP_USE_TLS", "true"))
        return cls(
            host=os.getenv("SMTP_HOST") or None,
            port=int(os.getenv("SMTP_PORT", "587")),
            sender=os.getenv("SMTP_FROM_EMAIL") or os.getenv("SMTP_FROM") or None,
            username=os.getenv("SMTP_USERNAME") or os.getenv("SMTP_USER") or None,
            password=os.getenv("SMTP_PASSWORD") or None,
            starttls=starttls_value.strip().lower() in {"1", "true", "yes"},
            use_ssl=os.getenv("SMTP_USE_SSL", "false").strip().lower() in {"1", "true", "yes"},
            timeout=float(os.getenv("SMTP_TIMEOUT_SECONDS", "15")),
        )


class EmailService:
    def __init__(self, config=None):
        self.config = config or SMTPConfig.from_environment()

    @property
    def is_configured(self):
        config = self.config
        return bool(
            config.host and config.sender and config.port > 0 and config.timeout > 0
            and ((config.username is None) == (config.password is None))
            and not (config.starttls and config.use_ssl)
            and (config.username is None or config.starttls or config.use_ssl)
        )

    async def send(self, recipient, subject, body):
        config = self.config
        if not self.is_configured:
            raise EmailDeliveryError("smtp_not_configured", "SMTP settings are incomplete or invalid.")
        if not isinstance(subject, str) or not subject.strip() or "\r" in subject or "\n" in subject:
            raise EmailDeliveryError("invalid_email", "Email subject is invalid.")
        if not isinstance(body, str) or not body.strip():
            raise EmailDeliveryError("invalid_email", "Email body is required.")
        try:
            recipient = validate_email(recipient, check_deliverability=False).normalized
            sender = validate_email(config.sender, check_deliverability=False).normalized
        except (EmailNotValidError, TypeError) as exc:
            raise EmailDeliveryError("invalid_email", "Email address is invalid.") from exc

        message = EmailMessage()
        message["From"] = sender
        message["To"] = recipient
        message["Subject"] = subject.strip()
        message.set_content(body)
        try:
            await asyncio.to_thread(self._send_sync, message)
        except (OSError, smtplib.SMTPException, ValueError) as exc:
            logger.warning("SMTP delivery failed (%s)", type(exc).__name__)
            raise EmailDeliveryError("smtp_delivery_failed", "Email delivery failed.") from exc

    def _send_sync(self, message):
        config = self.config
        context = ssl.create_default_context()
        if config.use_ssl:
            with smtplib.SMTP_SSL(config.host, config.port, timeout=config.timeout, context=context) as server:
                self._send_message(server, message, use_starttls=False)
        else:
            with smtplib.SMTP(config.host, config.port, timeout=config.timeout) as server:
                self._send_message(server, message, use_starttls=config.starttls)

    def _send_message(self, server, message, *, use_starttls):
        config = self.config
        if use_starttls:
            server.ehlo()
            server.starttls(context=ssl.create_default_context())
            server.ehlo()
        if config.username:
            server.login(config.username, config.password)
        server.send_message(message)


class MongoReminderLedger:
    """Claim each assignment/student/deadline once across concurrent cron runs."""

    def __init__(self, database, clock=None):
        self.collection = database["email_reminders"]
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._initialized = False

    async def initialize(self):
        if self._initialized:
            return
        await self.collection.create_index(
            "created_at", expireAfterSeconds=REMINDER_LEDGER_RETENTION_SECONDS,
            name="email_reminder_expiry",
        )
        self._initialized = True

    async def claim(self, key):
        await self.initialize()
        now = self.clock()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        lease_until = now + timedelta(minutes=15)
        query = {
            "_id": key,
            "status": {"$ne": "sent"},
            "$or": [{"lease_until": {"$lte": now}}, {"lease_until": {"$exists": False}}],
        }
        claimed = await self.collection.update_one(
            query,
            {"$set": {"status": "sending", "lease_until": lease_until}},
        )
        if claimed.matched_count:
            return True
        try:
            await self.collection.insert_one({
                "_id": key,
                "status": "sending",
                "created_at": now,
                "lease_until": lease_until,
            })
            return True
        except DuplicateKeyError:
            return False

    async def mark_sent(self, key):
        result = await self.collection.update_one(
            {"_id": key, "status": "sending"},
            {"$set": {"status": "sent", "sent_at": self.clock()}, "$unset": {"lease_until": ""}},
        )
        if result.matched_count != 1:
            raise EmailDeliveryError("reminder_ledger_failed", "Could not record sent reminder.")

    async def release(self, key):
        await self.collection.update_one(
            {"_id": key, "status": "sending"},
            {"$set": {"status": "retry", "lease_until": self.clock()}},
        )


def _deadline(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime):
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _student(user):
    if not isinstance(user, dict) or user.get("is_active", True) is False:
        return False
    role = getattr(user.get("role"), "value", user.get("role"))
    return str(role or "student").lower() == "student"


class AssignmentReminderService:
    def __init__(self, store, email_service, *, ledger=None, reminder_hours=24, clock=None):
        if reminder_hours < 1 or reminder_hours > 168:
            raise ValueError("reminder_hours must be between 1 and 168")
        self.store = store
        self.email_service = email_service
        self.ledger = ledger or MongoReminderLedger(store.db)
        self.reminder_hours = reminder_hours
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    async def send_due_reminders(self):
        now = self.clock()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        now = now.astimezone(timezone.utc)
        cutoff = now + timedelta(hours=self.reminder_hours)
        assignments = await self.store.list_assignments({}, limit=100000)
        if len(assignments) >= 100000:
            logger.warning("Assignment reminder scan reached its 100000-record limit")
        users = await self.store.list_users(limit=100000)
        users_by_id = {
            _record_id(user): user for user in users
            if _student(user) and _record_id(user)
        }
        sent = skipped = failed = 0

        for assignment in assignments:
            deadline = _deadline(assignment.get("deadline"))
            if deadline is None or not now <= deadline <= cutoff:
                continue
            recipients = await self._recipients(assignment, users_by_id)
            for user in recipients:
                address = user.get("email")
                if not isinstance(address, str) or not address.strip():
                    skipped += 1
                    continue
                user_id = _record_id(user)
                key = _reminder_key(assignment, user_id, deadline)
                if not await self.ledger.claim(key):
                    skipped += 1
                    continue
                title = str(assignment.get("title") or "your assignment").strip()[:150]
                try:
                    await self.email_service.send(
                        address,
                        f"Assignment deadline approaching: {title}",
                        f"The deadline for {title} is {deadline.isoformat()}. "
                        "Sign in to Cognify to review the assignment details.",
                    )
                except EmailDeliveryError as exc:
                    await self.ledger.release(key)
                    failed += 1
                    logger.warning("Assignment reminder delivery failed (%s)", exc.code)
                    continue
                await self.ledger.mark_sent(key)
                sent += 1
        return {"sent": sent, "skipped": skipped, "failed": failed}

    async def _recipients(self, assignment, users_by_id):
        classroom_id = assignment.get("classroom_id")
        if not classroom_id:
            return list(users_by_id.values())
        classroom = await self.store.get_classroom(classroom_id)
        if not classroom:
            return []
        recipients = []
        for user_id in dict.fromkeys(classroom.get("student_ids", [])):
            if not isinstance(user_id, str):
                continue
            user = users_by_id.get(user_id)
            if user is not None:
                recipients.append(user)
        return recipients


def _record_id(record):
    value = record.get("id") or record.get("_id") if isinstance(record, dict) else None
    return value if isinstance(value, str) and 0 < len(value) <= 200 else None


def _reminder_key(assignment, user_id, deadline):
    from hashlib import sha256

    assignment_id = _record_id(assignment)
    if assignment_id is None or user_id is None:
        raise EmailDeliveryError("invalid_reminder", "Reminder record is missing an identifier.")
    value = f"{assignment_id}\0{user_id}\0{deadline.isoformat()}".encode("utf-8")
    return sha256(value).hexdigest()
