"""
AI usage tracking and free-vs-Pro daily limits (S4 / W13).

Contract for other members (Akram, Arik, Mim):
- A user's plan is the string field ``plan`` on the user record: ``"pro"`` or
  ``"free"`` (missing = free). Arik's payments module sets it to ``"pro"`` when a
  subscription is paid; nothing here writes it.
- ``GET /api/ai/usage`` returns the plan, daily limit, used, remaining and reset time.
- When the daily limit is used up, AI endpoints answer HTTP 429 with the message in
  ``detail`` and ``X-AI-Quota-*`` headers.
- Tokens are ESTIMATED (about 4 characters per token); the cost is an estimate too.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from app.core.config import get_settings

PLAN_FREE = "free"
PLAN_PRO = "pro"


class AIQuotaExceededError(Exception):
    """Raised when a user has used up today's AI requests for their plan."""

    def __init__(self, plan: str, limit: int, resets_at: datetime):
        self.plan = plan
        self.limit = limit
        self.resets_at = resets_at
        self.retry_after = max(1, int((resets_at - datetime.now(timezone.utc)).total_seconds()))
        upgrade = " Upgrade to Pro for a higher daily limit." if plan == PLAN_FREE else ""
        super().__init__(
            f"Daily AI limit reached ({limit} requests/day on the {plan.capitalize()} plan). "
            f"It resets at {resets_at.strftime('%H:%M')} UTC.{upgrade}"
        )


def estimate_tokens(text: Optional[str]) -> int:
    """Rough token estimate (about 4 characters per token)."""
    return (len(text) + 3) // 4 if text else 0


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _next_reset() -> datetime:
    now = datetime.now(timezone.utc)
    return (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)


class UsageService:
    """Reads, checks and records per-user daily AI usage."""

    def __init__(self, data_store):
        self.store = data_store

    @staticmethod
    def normalize_plan(plan: Optional[str]) -> str:
        return PLAN_PRO if str(plan or "").lower() == PLAN_PRO else PLAN_FREE

    @staticmethod
    def limit_for(plan: str) -> int:
        settings = get_settings()
        return settings.AI_DAILY_LIMIT_PRO if plan == PLAN_PRO else settings.AI_DAILY_LIMIT_FREE

    async def plan_of(self, user_id: str) -> str:
        user = await self.store.get_user(user_id)
        return self.normalize_plan((user or {}).get("plan"))

    async def get_usage(self, user_id: str, plan: Optional[str] = None) -> Dict[str, Any]:
        plan = self.normalize_plan(plan) if plan is not None else await self.plan_of(user_id)
        limit = self.limit_for(plan)
        rec = await self.store.get_ai_usage(user_id, _today())
        used = int(rec.get("requests", 0))
        tokens_in = int(rec.get("tokens_in", 0))
        tokens_out = int(rec.get("tokens_out", 0))
        cost = (tokens_in + tokens_out) / 1000 * get_settings().AI_COST_PER_1K_TOKENS_USD
        return {
            "plan": plan,
            "limit": limit,
            "used": used,
            "remaining": max(0, limit - used),
            "resets_at": _next_reset().isoformat(),
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "estimated_cost_usd": round(cost, 6),
            "by_feature": dict(rec.get("by_feature", {})),
        }

    async def enforce(self, user_id: str) -> None:
        """Raise AIQuotaExceededError when today's quota is used up."""
        usage = await self.get_usage(user_id)
        if usage["remaining"] <= 0:
            raise AIQuotaExceededError(usage["plan"], usage["limit"], _next_reset())

    async def record(
        self, user_id: str, feature: str, prompt: Optional[str], response: Optional[str]
    ) -> None:
        """Count one successful AI request with estimated tokens."""
        await self.store.add_ai_usage(
            user_id, _today(), feature, estimate_tokens(prompt), estimate_tokens(response)
        )
