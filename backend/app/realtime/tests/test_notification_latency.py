"""Optional notification delivery must not hold a room's mutation lock."""

import asyncio

from app.realtime.service import LiveQuizService


class BlockedNotifications:
    def __init__(self):
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def publish(self, *_args, **_kwargs):
        self.started.set()
        await self.release.wait()


def test_blocked_start_notification_does_not_delay_current_question_answers(teacher, student, quiz_payload):
    async def scenario():
        notifications = BlockedNotifications()
        service = LiveQuizService(notifications=notifications)
        code = (await service.create_session(teacher, quiz_payload))["room_code"]
        await service.join_session(code, student)
        advance = asyncio.create_task(service.advance(code, teacher))
        try:
            await asyncio.wait_for(notifications.started.wait(), timeout=1)
            assert not advance.done(), "The notification transport is deliberately blocked"
            current = await asyncio.wait_for(service.snapshot(code, student), timeout=0.3)
            assert current["status"] == "active"
            accepted = await asyncio.wait_for(
                service.answer(code, student, current["question"]["id"], 1), timeout=0.3,
            )
            assert accepted["type"] == "answer_accepted"
            updated = await asyncio.wait_for(service.snapshot(code, student), timeout=0.3)
            assert updated["submitted_answer"] == 1
            assert updated["leaderboard"][0]["score"] == 1000
        finally:
            notifications.release.set()
            await asyncio.wait_for(advance, timeout=1)

    asyncio.run(scenario())


def test_blocked_result_notification_does_not_delay_final_state_or_idempotent_end(teacher, student, quiz_payload):
    async def scenario():
        notifications = BlockedNotifications()
        notifications.release.set()
        service = LiveQuizService(notifications=notifications)
        code = (await service.create_session(teacher, quiz_payload))["room_code"]
        await service.join_session(code, student)
        await service.advance(code, teacher)
        notifications.started.clear()
        notifications.release.clear()
        ending = asyncio.create_task(service.end(code, teacher))
        try:
            await asyncio.wait_for(notifications.started.wait(), timeout=1)
            assert not ending.done(), "The result notification transport is deliberately blocked"
            final = await asyncio.wait_for(service.snapshot(code, student), timeout=0.3)
            assert final["status"] == "finished"
            repeated = await asyncio.wait_for(service.end(code, teacher), timeout=0.3)
            assert repeated["status"] == "finished"
            assert repeated["leaderboard"] == final["leaderboard"]
        finally:
            notifications.release.set()
            await asyncio.wait_for(ending, timeout=1)

    asyncio.run(scenario())
