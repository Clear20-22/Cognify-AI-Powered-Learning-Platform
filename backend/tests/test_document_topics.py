"""FR-DOC-05: important-topics list, separate from the summary."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from main import app
from app.api.deps import get_ai_service, get_current_user, get_document_service
from app.services.ai_service import AIService


def test_parse_json_array():
    raw = 'Here you go: ["Sorting", "Graphs", "sorting", " Hashing "]'
    assert AIService._parse_topic_list(raw) == ["Sorting", "Graphs", "Hashing"]


def test_parse_bullets_and_numbers():
    raw = "1. **Recursion**\n- Dynamic programming\n* Big-O notation\nplain sentence"
    assert AIService._parse_topic_list(raw) == [
        "Recursion", "Dynamic programming", "Big-O notation"]


def test_parse_limit_and_empty():
    assert len(AIService._parse_topic_list(str([f"t{i}" for i in range(20)]).replace("'", '"'), 5)) == 5
    assert AIService._parse_topic_list("") == []


@pytest.fixture
def overrides():
    doc_service = SimpleNamespace(
        get_document=AsyncMock(return_value=SimpleNamespace(processing_status="completed")),
        get_document_text_chunks=AsyncMock(return_value=["lecture text"]),
    )
    ai = SimpleNamespace(
        generate_important_topics=AsyncMock(return_value=["Sorting", "Graphs"]),
        generate_summary=AsyncMock(return_value="A summary"),
    )
    app.dependency_overrides[get_document_service] = lambda: doc_service
    app.dependency_overrides[get_ai_service] = lambda: ai
    app.dependency_overrides[get_current_user] = lambda: {"id": "u1"}
    yield ai
    for dep in (get_document_service, get_ai_service, get_current_user):
        app.dependency_overrides.pop(dep, None)


def test_endpoint_returns_topics_not_summary(test_client, overrides):
    res = test_client.post("/api/documents/d1/process", json={"action": "important_topics"})
    assert res.status_code == 200
    body = res.json()
    assert body["result"] == {"topics": ["Sorting", "Graphs"]}
    overrides.generate_summary.assert_not_awaited()


def test_summary_has_no_topics(test_client, overrides):
    res = test_client.post("/api/documents/d1/process", json={"action": "summarize"})
    assert res.json()["result"] == {"summary": "A summary"}
