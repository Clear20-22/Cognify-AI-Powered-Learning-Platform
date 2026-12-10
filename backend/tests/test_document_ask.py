"""FR-DOC-07: questions answered from the document's own text."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from main import app
from app.api.deps import get_ai_service, get_current_user, get_document_service
from app.services.ai_service import AIService

PASSAGES = [
    {"page": 4, "text": "Chapter 1. Binary search halves the sorted array each step, giving O(log n)."},
    {"page": 7, "text": "Chapter 2. Hash tables map keys to buckets using a hash function."},
    {"page": 9, "text": "Chapter 3. Graphs are traversed with BFS or DFS."},
]
CHUNKS = [p["text"] for p in PASSAGES]
DOC = SimpleNamespace(processing_status="completed", filename="algos.pdf", file_type="pdf")


def test_select_relevant_chunks_ranks_by_overlap():
    top = AIService.select_relevant_chunks("How does binary search work?", CHUNKS, limit=1)
    assert top == [CHUNKS[0]]


def test_select_relevant_chunks_none_when_unrelated():
    assert AIService.select_relevant_chunks("Who won the world cup?", CHUNKS) == []


@pytest.mark.asyncio
async def test_unrelated_question_not_sent_to_ai():
    ai = AIService.__new__(AIService)
    ai.generate_response_async = AsyncMock()
    answer, grounded, cites = await ai.answer_document_question("Who won the world cup?", PASSAGES)
    assert (answer, grounded, cites) == (AIService.NOT_IN_DOCUMENT, False, [])
    ai.generate_response_async.assert_not_awaited()


@pytest.mark.asyncio
async def test_prompt_contains_only_relevant_excerpt_and_question():
    ai = AIService.__new__(AIService)
    ai.generate_response_async = AsyncMock(return_value="It halves the array each step.")
    answer, grounded, cites = await ai.answer_document_question("How does binary search work?", PASSAGES)
    prompt = ai.generate_response_async.await_args.args[0]
    assert "Binary search halves" in prompt and "Hash tables" not in prompt
    assert "ONLY" in prompt and "[Excerpt 1 - page 4]" in prompt
    assert grounded and answer.startswith("It halves")
    assert [c["page"] for c in cites] == [4]  # no USED line -> falls back to what was sent


@pytest.mark.asyncio
async def test_model_saying_not_found_is_ungrounded():
    ai = AIService.__new__(AIService)
    ai.generate_response_async = AsyncMock(return_value=AIService.NOT_IN_DOCUMENT)
    _, grounded, cites = await ai.answer_document_question("binary search complexity?", PASSAGES)
    assert grounded is False and cites == []


@pytest.mark.asyncio
async def test_citations_follow_the_excerpts_the_model_says_it_used():
    ai = AIService.__new__(AIService)
    ai.generate_response_async = AsyncMock(
        return_value="Hash tables use a hash function; search is O(log n).\nUSED: 2, 1")
    answer, grounded, cites = await ai.answer_document_question(
        "hash function and binary search", PASSAGES)
    assert "USED" not in answer
    assert grounded and sorted(c["page"] for c in cites) == [4, 7]


@pytest.mark.asyncio
async def test_used_none_gives_no_citations():
    ai = AIService.__new__(AIService)
    ai.generate_response_async = AsyncMock(return_value="General knowledge answer.\nUSED: none")
    _, _, cites = await ai.answer_document_question("binary search", PASSAGES)
    assert cites == []


def test_citation_excerpt_is_shortened_and_flattened():
    c = AIService._citation({"page": 3, "text": "word\n" * 100})
    assert c["page"] == 3 and len(c["excerpt"]) <= 201 and "\n" not in c["excerpt"]


@pytest.fixture
def api():
    svc = SimpleNamespace(
        get_document=AsyncMock(return_value=DOC),
        get_document_passages=AsyncMock(return_value=PASSAGES),
    )
    ai = SimpleNamespace(answer_document_question=AsyncMock(
        return_value=("O(log n)", True, [{"page": 4, "excerpt": "Binary search halves"}])))
    app.dependency_overrides[get_document_service] = lambda: svc
    app.dependency_overrides[get_ai_service] = lambda: ai
    app.dependency_overrides[get_current_user] = lambda: {"id": "ask-user"}
    yield svc, ai
    for dep in (get_document_service, get_ai_service, get_current_user):
        app.dependency_overrides.pop(dep, None)


def test_ask_endpoint_ok(test_client, api):
    res = test_client.post("/api/documents/d1/ask", json={"question": "binary search?"})
    assert res.status_code == 200
    assert res.json() == {
        "success": True, "answer": "O(log n)", "grounded": True,
        "citations": [{"document_id": "d1", "document": "algos.pdf", "page": 4,
                       "unit": "page", "excerpt": "Binary search halves"}],
    }


def test_slide_decks_cite_slides(test_client, api):
    api[0].get_document.return_value = SimpleNamespace(
        processing_status="completed", filename="deck.pptx", file_type="pptx")
    res = test_client.post("/api/documents/d1/ask", json={"question": "binary search?"})
    assert res.json()["citations"][0]["unit"] == "slide"


def test_ask_rejects_blank_question(test_client, api):
    res = test_client.post("/api/documents/d1/ask", json={"question": "   "})
    assert res.status_code == 400


def test_ask_unknown_document_404(test_client, api):
    api[0].get_document.return_value = None
    res = test_client.post("/api/documents/nope/ask", json={"question": "hi there"})
    assert res.status_code == 404


def test_ask_unfinished_document_400(test_client, api):
    api[0].get_document.return_value = SimpleNamespace(
        processing_status="failed", filename="x.pdf", file_type="pdf")
    res = test_client.post("/api/documents/d1/ask", json={"question": "hi there"})
    assert res.status_code == 400
