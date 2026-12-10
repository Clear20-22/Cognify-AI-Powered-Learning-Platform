"""
Unit tests for AI Provider Strategy, Chain of Responsibility, and Resilience Decorator.
"""

import pytest
from app.services.ai_providers import MockProvider, AIProviderFactory, AIProviderChain
from app.services.ai_providers.resilience import with_retry_and_backoff


def test_mock_provider_response():
    provider = MockProvider()
    assert provider.name == "mock"
    assert provider.is_available() is True
    
    res = provider.generate_response("What is Python?")
    assert "Demo Mode Response" in res
    assert "What is Python?" in res


def test_mock_provider_exam_questions():
    provider = MockProvider()
    questions = provider.generate_exam_questions(topic="Data Structures", num_questions=3)
    assert len(questions) == 3
    assert questions[0]["correct_answer"] == 1
    assert "Data Structures" in questions[0]["question"]


def test_ai_provider_chain_failover():
    chain = AIProviderChain([MockProvider()])
    assert chain.primary_provider.name == "mock"
    
    result = chain.execute("generate_response", "Test Prompt")
    assert "Demo Mode Response" in result


def test_retry_decorator_success():
    call_count = 0

    @with_retry_and_backoff(max_retries=3, initial_delay=0.01)
    def flaky_func():
        nonlocal call_count
        call_count += 1
        if call_count < 2:
            raise ValueError("Temporary failure")
        return "Success"

    assert flaky_func() == "Success"
    assert call_count == 2


def test_retry_decorator_exhaustion():
    @with_retry_and_backoff(max_retries=2, initial_delay=0.01)
    def failing_func():
        raise RuntimeError("Persistent error")

    with pytest.raises(RuntimeError):
        failing_func()


@pytest.mark.asyncio
async def test_ai_service_timeout_raises_ai_timeout_error():
    import time
    from app.services.ai_service import AIService, AITimeoutError

    service = AIService()

    def slow_generate(prompt, context=None):
        time.sleep(0.2)
        return "too late"

    service.generate_response = slow_generate

    with pytest.raises(AITimeoutError, match="timed out"):
        await service.generate_response_async("Hello", timeout=0.05)


def test_chat_endpoint_returns_504_on_timeout(test_client, make_user, monkeypatch):
    from app.services.ai_service import AIService, AITimeoutError

    async def mock_timeout(self, prompt, context=None, timeout=None):
        raise AITimeoutError("AI request timed out after 30 seconds. Please try again.")

    monkeypatch.setattr(AIService, "generate_response_async", mock_timeout)

    uid, headers = make_user("timeout@example.com")
    res = test_client.post(
        "/api/chat",
        json={"message": "Explain photosynthesis"},
        headers=headers,
    )
    assert res.status_code == 504
    assert "timed out" in res.json()["detail"].lower()


def test_chat_endpoint_rate_limit_per_user(test_client, make_user, monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "AI_RATE_LIMIT_PER_HOUR", 2)

    # Never call the real AI provider: the test must pass with or without an API key.
    from app.services.ai_service import AIService

    async def fake_response(self, prompt, context=None, timeout=None):
        return "mocked answer"

    monkeypatch.setattr(AIService, "generate_response_async", fake_response)

    _, headers1 = make_user("rl1@example.com")
    _, headers2 = make_user("rl2@example.com")
    for i in range(2):
        res = test_client.post(
            "/api/chat",
            json={"message": f"Question {i}"},
            headers=headers1,
        )
        assert res.status_code == 200

    blocked = test_client.post(
        "/api/chat",
        json={"message": "Question 3"},
        headers=headers1,
    )
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
    assert "rate limit" in blocked.json()["detail"].lower()

    # Different user still has their own quota
    other = test_client.post(
        "/api/chat",
        json={"message": "Question 1"},
        headers=headers2,
    )
    assert other.status_code == 200


def test_create_chat_endpoint_rate_limit(test_client, make_user, monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "AI_RATE_LIMIT_PER_HOUR", 1)

    uid, headers = make_user("rl3@example.com")
    ok = test_client.post(
        "/api/chats",
        json={"user_id": uid, "topic": "Calculus", "difficulty": "beginner"},
        headers=headers,
    )
    assert ok.status_code == 200

    blocked = test_client.post(
        "/api/chats",
        json={"user_id": uid, "topic": "Physics", "difficulty": "beginner"},
        headers=headers,
    )
    assert blocked.status_code == 429
