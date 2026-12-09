"""AI usage endpoint (S4 / W13): remaining quota and plan for the signed-in user."""

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_current_active_user, get_usage_service
from app.services.usage_service import AIQuotaExceededError, UsageService

router = APIRouter(prefix="/ai")


@router.get("/usage")
async def get_ai_usage(
    current_user: Dict[str, Any] = Depends(get_current_active_user),
    usage_service: UsageService = Depends(get_usage_service),
):
    """
    Today's AI usage for the signed-in user.

    Returns `plan` (free/pro), `limit`, `used`, `remaining`, `resets_at` (UTC),
    estimated `tokens_in`/`tokens_out`/`estimated_cost_usd`, and `by_feature` counts.
    """
    return await usage_service.get_usage(
        current_user["id"], plan=current_user.get("plan")
    )


def quota_exceeded_http(error: AIQuotaExceededError) -> HTTPException:
    """Translate a used-up daily quota into the HTTP 429 contract."""
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=str(error),
        headers={
            "Retry-After": str(error.retry_after),
            "X-AI-Quota-Plan": error.plan,
            "X-AI-Quota-Limit": str(error.limit),
            "X-AI-Quota-Reset": error.resets_at.isoformat(),
        },
    )
