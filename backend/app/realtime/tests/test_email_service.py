import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.services.email_service import (
    AssignmentReminderService,
    EmailDeliveryError,
    EmailService,
    SMTPConfig,
)


class _FakeLedger:
    def __init__(self):
        self.pending = set()
        self.sent = set()

    async def claim(self, key):
        if key in self.pending or key in self.sent:
            return False
        self.pending.add(key)
        return True

    async def mark_sent(self, key):
        self.pending.remove(key)
        self.sent.add(key)

    async def release(self, key):
        self.pending.discard(key)


class _FakeStore:
    def __init__(self, now):
        self.assignments = [
            {"id": "due", "title": "Due soon", "deadline": (now + timedelta(hours=12)).isoformat(),
             "classroom_id": "class-1"},
            {"id": "later", "title": "Not yet", "deadline": (now + timedelta(hours=30)).isoformat()},
            {"id": "expired", "title": "Expired", "deadline": (now - timedelta(minutes=1)).isoformat()},
        ]
        self.users = [
            {"id": "student-1", "role": "student", "is_active": True, "email": "student@example.test"},
            {"id": "student-2", "role": "student", "is_active": True},
            {"id": "inactive", "role": "student", "is_active": False, "email": "inactive@example.test"},
            {"id": "teacher", "role": "teacher", "is_active": True, "email": "teacher@example.test"},
        ]

    async def list_assignments(self, filters, limit):
        return self.assignments

    async def list_users(self, limit):
        return self.users

    async def get_classroom(self, classroom_id):
        return {"id": classroom_id, "student_ids": ["student-1", "student-2", "inactive", "teacher"]}


class _FakeEmailService:
    def __init__(self):
        self.sent = []
        self.fail_next = False

    async def send(self, recipient, subject, body):
        if self.fail_next:
            self.fail_next = False
            raise EmailDeliveryError("smtp_delivery_failed", "Email delivery failed.")
        self.sent.append((recipient, subject, body))


def test_smtp_requires_complete_tls_safe_configuration():
    service = EmailService(SMTPConfig(
        host=None, port=587, sender=None, username=None, password=None,
        starttls=True, use_ssl=False, timeout=15,
    ))

    with pytest.raises(EmailDeliveryError) as error:
        asyncio.run(service.send("student@example.test", "Subject", "Body"))

    assert error.value.code == "smtp_not_configured"


def test_assignment_reminders_only_send_once_to_active_class_students_with_email():
    now = datetime(2026, 12, 9, 12, tzinfo=timezone.utc)
    store = _FakeStore(now)
    email_service = _FakeEmailService()
    ledger = _FakeLedger()
    service = AssignmentReminderService(
        store, email_service, ledger=ledger, clock=lambda: now
    )

    first = asyncio.run(service.send_due_reminders())
    second = asyncio.run(service.send_due_reminders())

    assert first == {"sent": 1, "skipped": 1, "failed": 0}
    assert second == {"sent": 0, "skipped": 2, "failed": 0}
    assert len(email_service.sent) == 1
    recipient, subject, body = email_service.sent[0]
    assert recipient == "student@example.test"
    assert subject == "Assignment deadline approaching: Due soon"
    assert "2026-12-10T00:00:00+00:00" in body


def test_failed_reminder_releases_its_claim_for_a_later_retry():
    now = datetime(2026, 12, 9, 12, tzinfo=timezone.utc)
    email_service = _FakeEmailService()
    email_service.fail_next = True
    ledger = _FakeLedger()
    service = AssignmentReminderService(
        _FakeStore(now), email_service, ledger=ledger, clock=lambda: now
    )

    failed = asyncio.run(service.send_due_reminders())
    retried = asyncio.run(service.send_due_reminders())

    assert failed == {"sent": 0, "skipped": 1, "failed": 1}
    assert retried == {"sent": 1, "skipped": 1, "failed": 0}
    assert len(email_service.sent) == 1
