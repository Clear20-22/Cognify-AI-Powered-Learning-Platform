"""FR-DOC-07: questions answered from the document's own text."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from main import app
from app.api.deps import get_ai_service, get_current_user, get_document_service
from app.services.ai_service import AIService

CHUNKS = [
    "Chapter 1. Binary search halves the sorted array each step, giving O(log n).",
    "Chapter 2. Hash tables map keys to buckets using a hash function.",
    "Chapter 3. Graphs are traversed with BFS or DFS.",
]


def test_select_relevant_chunks_ranks_by_overlap():
    top = AIService.select_relevant_chunks("How does binary search work?", CHUNKS, limit=1)
    assert top == [CHUNKS[0]]


def test_select_relevant_chunks_none_when_unrelated():
    assert AIService.select_relevant_chunks("Who won the world cup?", CHUNKS) == []


@pytest.mark.asyncio
async def test_unrelated_question_not_sent_to_ai():
    ai = AIService.__new__(AIService)
    ai.generate_response_async = AsyncMock()
    answer, grounded = await ai.answer_document_question("Who won the world cup?", CHUNKS)
    assert (answer, grounded) == (AIService.NOT_IN_DOCUMENT, False)
    ai.generate_response_async.assert_not_awaited()


@pytest.mark.asyncio
async def test_prompt_contains_only_relevant_excerpt_and_question():
    ai = AIService.__new__(AIService)
    ai.generate_response_async = AsyncMock(return_value="It halves the array each step.")
    answer, grounded = await ai.answer_document_question("How does binary search work?", CHUNKS)
    prompt = ai.generate_response_async.await_args.args[0]
    assert "Binary search halves" in prompt and "Hash tables" not in prompt
    assert "ONLY" in prompt
    assert grounded and answer.startswith("It halves")


@pytest.mark.asyncio
async def test_model_saying_not_found_is_ungrounded():
    ai = AIService.__new__(AIService)
    ai.generate_response_async = AsyncMock(return_value=AIService.NOT_IN_DOCUMENT)
    _, grounded = await ai.answer_document_question("binary search complexity?", CHUNKS)
    assert grounded is False


@pytest.fixture
def api():
    doc = SimpleNamespace(processing_status="completed")
    svc = SimpleNamespace(
        get_document=AsyncMock(return_value=doc),
        get_document_text_chunks=AsyncMock(return_value=CHUNKS),
    )
    ai = SimpleNamespace(answer_document_question=AsyncMock(return_value=("O(log n)", True)))
    app.dependency_overrides[get_document_service] = lambda: svc
    app.dependency_overrides[get_ai_service] = lambda: ai
    app.dependency_overrides[get_current_user] = lambda: {"id": "ask-user"}
    yield svc, ai
    for dep in (get_document_service, get_ai_service, get_current_user):
        app.dependency_overrides.pop(dep, None)


def test_ask_endpoint_ok(test_client, api):
    res = test_client.post("/api/documents/d1/ask", json={"question": "binary search?"})
    assert res.status_code == 200
    assert res.json() == {"success": True, "answer": "O(log n)", "grounded": True}


def test_ask_rejects_blank_question(test_client, api):
    res = test_client.post("/api/documents/d1/ask", json={"question": "   "})
    assert res.status_code == 400


def test_ask_unknown_document_404(test_client, api):
    api[0].get_document.return_value = None
    res = test_client.post("/api/documents/nope/ask", json={"question": "hi there"})
    assert res.status_code == 404


def test_ask_unfinished_document_400(test_client, api):
    api[0].get_document.return_value = SimpleNamespace(processing_status="failed")
    res = test_client.post("/api/documents/d1/ask", json={"question": "hi there"})
    assert res.status_code == 400
