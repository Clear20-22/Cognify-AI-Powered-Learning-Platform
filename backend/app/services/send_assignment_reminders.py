"""Scheduled entry point for assignment deadline reminder emails."""

import asyncio
import logging
import os

from dotenv import load_dotenv

from app.database import Database
from app.db.base import MongoDataStore
from app.services.email_service import (
    AssignmentReminderService,
    EmailDeliveryError,
    EmailService,
)


logger = logging.getLogger(__name__)


async def run():
    load_dotenv()
    email_service = EmailService()
    if not email_service.is_configured:
        raise EmailDeliveryError("smtp_not_configured", "SMTP settings are incomplete or invalid.")
    if not await Database.connect_db():
        raise RuntimeError("Assignment reminder job requires a reachable MongoDB database.")
    try:
        store = MongoDataStore(Database.get_db())
        reminder_hours = int(os.getenv("ASSIGNMENT_REMINDER_HOURS", "24"))
        service = AssignmentReminderService(
            store, email_service, reminder_hours=reminder_hours
        )
        result = await service.send_due_reminders()
        logger.info(
            "Assignment reminder run completed: sent=%d skipped=%d failed=%d",
            result["sent"], result["skipped"], result["failed"],
        )
        if result["failed"]:
            raise RuntimeError(f"{result['failed']} assignment reminder emails failed.")
    finally:
        await Database.close_db()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run())
