"""S4: AI usage tracking and free-vs-Pro daily limits."""

import pytest

from main import app
from app.api.deps import get_current_active_user
from app.core.config import get_settings
from app.services.usage_service import (
    AIQuotaExceededError, UsageService, estimate_tokens,
)


@pytest.fixture
def limits(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "AI_DAILY_LIMIT_FREE", 2)
    monkeypatch.setattr(s, "AI_DAILY_LIMIT_PRO", 5)
    return s


def test_estimate_tokens():
    assert estimate_tokens("") == 0 and estimate_tokens(None) == 0
    assert estimate_tokens("abcd") == 1 and estimate_tokens("abcde") == 2


def test_plan_normalisation():
    assert UsageService.normalize_plan("pro") == "pro"
    assert UsageService.normalize_plan("PRO") == "pro"
    assert UsageService.normalize_plan(None) == "free"
    assert UsageService.normalize_plan("enterprise") == "free"


@pytest.mark.asyncio
async def test_record_and_get_usage(in_memory_store, limits):
    svc = UsageService(in_memory_store)
    await svc.record("u1", "chat", "a" * 40, "b" * 80)
    await svc.record("u1", "document_ask", "q", "a")
    usage = await svc.get_usage("u1", plan="free")
    assert (usage["plan"], usage["limit"], usage["used"], usage["remaining"]) == ("free", 2, 2, 0)
    assert usage["tokens_in"] == 11 and usage["tokens_out"] == 21
    assert usage["by_feature"] == {"chat": 1, "document_ask": 1}
    assert usage["estimated_cost_usd"] > 0 and usage["resets_at"].endswith("+00:00")
    # another user is unaffected
    assert (await svc.get_usage("u2", plan="free"))["used"] == 0


@pytest.mark.asyncio
async def test_free_user_blocked_at_limit_but_pro_continues(in_memory_store, limits):
    await in_memory_store.add_user("free1", {"id": "free1"})
    await in_memory_store.add_user("pro1", {"id": "pro1", "plan": "pro"})
    svc = UsageService(in_memory_store)
    for uid in ("free1", "pro1"):
        await svc.record(uid, "chat", "q", "a")
        await svc.record(uid, "chat", "q", "a")
    with pytest.raises(AIQuotaExceededError) as err:
        await svc.enforce("free1")
    assert err.value.limit == 2 and "Upgrade to Pro" in str(err.value)
    await svc.enforce("pro1")  # 2 of 5 used
    assert (await svc.get_usage("pro1"))["remaining"] == 3


def test_usage_endpoint_requires_login(test_client):
    assert test_client.get("/api/ai/usage").status_code == 401


def test_usage_endpoint_returns_quota(test_client, limits):
    app.dependency_overrides[get_current_active_user] = lambda: {"id": "api-u1", "plan": "pro"}
    try:
        body = test_client.get("/api/ai/usage").json()
    finally:
        app.dependency_overrides.pop(get_current_active_user, None)
    assert body["plan"] == "pro" and body["limit"] == 5
    assert body["used"] == 0 and body["remaining"] == 5


def test_chat_returns_429_with_headers_when_daily_limit_used(test_client, make_user, limits):
    _, headers = make_user("quota@example.com")
    payload = {"message": "Explain recursion"}
    assert test_client.post("/api/chat", json=payload, headers=headers).status_code == 200
    assert test_client.post("/api/chat", json=payload, headers=headers).status_code == 200
    res = test_client.post("/api/chat", json=payload, headers=headers)
    assert res.status_code == 429
    assert "Daily AI limit reached" in res.json()["detail"]
    assert res.headers["X-AI-Quota-Plan"] == "free"
    assert res.headers["X-AI-Quota-Limit"] == "2"
    assert int(res.headers["Retry-After"]) > 0


def test_pro_user_not_blocked_at_free_limit(test_client, make_user, limits):
    import asyncio
    uid, headers = make_user("pro@example.com")
    asyncio.run(app.state.data_store.update_user(uid, {"plan": "pro"}))
    payload = {"message": "Explain recursion"}
    for _ in range(3):  # free limit is 2
        assert test_client.post("/api/chat", json=payload, headers=headers).status_code == 200
