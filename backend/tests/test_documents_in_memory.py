"""Issue #12: the whole documents module must work on the in-memory store (no MongoDB)."""

from datetime import datetime

import pytest

from main import app
from app.db.init_db import InMemoryDataStore
from .test_document_pages import _make_pdf


@pytest.fixture
def pdf_bytes(tmp_path):
    path = tmp_path / "lecture.pdf"
    _make_pdf(path, ["Binary search halves the sorted array each step",
                     "Hash tables map keys to buckets with a hash function"])
    return path.read_bytes()


def _upload(client, headers, data, name="lecture.pdf"):
    return client.post("/api/documents/upload", files={"file": (name, data, "application/pdf")},
                       headers=headers)


def test_server_is_running_on_the_in_memory_store(test_client):
    assert isinstance(app.state.data_store, InMemoryDataStore)


def test_upload_list_get_download_delete_flow(test_client, make_user, pdf_bytes):
    _, headers = make_user("docs1@example.com")

    up = _upload(test_client, headers, pdf_bytes)
    assert up.status_code == 201, up.text
    doc_id = up.json()["id"]  # the upload response shows the status at creation ("pending")

    listed = test_client.get("/api/documents/", headers=headers)
    assert listed.status_code == 200 and listed.json()["total"] == 1

    one = test_client.get(f"/api/documents/{doc_id}", headers=headers)
    assert one.status_code == 200
    assert one.json()["processing_status"] == "completed"
    assert "Binary search" in one.json()["extracted_text"]

    # the file route is opened in an iframe, so it takes the token as a query parameter
    token = headers["Authorization"].split(" ", 1)[1]
    dl = test_client.get(f"/api/documents/{doc_id}/file", params={"token": token})
    assert dl.status_code == 200 and dl.content == pdf_bytes

    gone = test_client.delete(f"/api/documents/{doc_id}", headers=headers)
    assert gone.status_code == 204
    assert test_client.get(f"/api/documents/{doc_id}", headers=headers).status_code == 404
    assert test_client.get("/api/documents/", headers=headers).json()["total"] == 0


def test_documents_are_private_to_their_owner(test_client, make_user, pdf_bytes):
    _, owner = make_user("docs2@example.com")
    _, other = make_user("docs3@example.com")
    doc_id = _upload(test_client, owner, pdf_bytes).json()["id"]
    assert test_client.get(f"/api/documents/{doc_id}", headers=other).status_code == 404
    assert test_client.get("/api/documents/", headers=other).json()["total"] == 0
    assert test_client.delete(f"/api/documents/{doc_id}", headers=other).status_code == 404
    assert test_client.get(f"/api/documents/{doc_id}", headers=owner).status_code == 200


def test_ai_actions_and_ask_work_on_in_memory_documents(test_client, make_user, pdf_bytes):
    _, headers = make_user("docs4@example.com")
    doc_id = _upload(test_client, headers, pdf_bytes).json()["id"]
    for action in ("summarize", "important_topics"):
        res = test_client.post(f"/api/documents/{doc_id}/process", json={"action": action}, headers=headers)
        assert res.status_code == 200, (action, res.text)
    ask = test_client.post(f"/api/documents/{doc_id}/ask",
                           json={"question": "How does binary search work?"}, headers=headers)
    assert ask.status_code == 200, ask.text
    # PDF page numbers were kept, so the answer can cite page 1
    assert ask.json()["citations"][0]["page"] == 1


def test_quiz_attempts_are_saved_and_read_back(test_client, make_user, pdf_bytes):
    _, headers = make_user("docs5@example.com")
    doc_id = _upload(test_client, headers, pdf_bytes).json()["id"]
    assert test_client.get(f"/api/documents/{doc_id}/quiz/latest", headers=headers).status_code == 404

    questions = [{"question": "Q1?", "options": ["a", "b", "c", "d"], "correct": "A"},
                 {"question": "Q2?", "options": ["a", "b", "c", "d"], "correct": "B"}]
    sub = test_client.post(f"/api/documents/{doc_id}/quiz/submit", headers=headers, json={
        "document_id": doc_id, "questions": questions, "user_answers": {"0": "A", "1": "C"}})
    assert sub.status_code == 200, sub.text
    assert sub.json()["score"]["correct"] == 1

    latest = test_client.get(f"/api/documents/{doc_id}/quiz/latest", headers=headers)
    assert latest.status_code == 200 and latest.json()["id"] == sub.json()["id"]


def test_failed_document_keeps_its_error_on_the_record(test_client, make_user, tmp_path):
    """A scanned/empty PDF is marked Failed (FR-DOC-03) and the reason is stored on the in-memory record."""
    _, headers = make_user("docs6@example.com")
    blank = tmp_path / "blank.pdf"
    _make_pdf(blank, [""])
    up = _upload(test_client, headers, blank.read_bytes(), "blank.pdf")
    assert up.status_code == 201
    got = test_client.get(f"/api/documents/{up.json()['id']}", headers=headers).json()
    assert got["processing_status"] == "failed"
    assert "No readable text" in got["metadata"]["error"]


# ---- store contract (same behaviour the Mongo store provides) ---------------

@pytest.mark.asyncio
async def test_update_document_supports_dotted_keys():
    store = InMemoryDataStore()
    await store.add_document({"id": "d1", "user_id": "u1", "created_at": "2026-01-01", "metadata": {}})
    await store.update_document("d1", {"processing_status": "failed", "metadata.error": "boom"})
    doc = await store.get_document("d1")
    assert doc["processing_status"] == "failed" and doc["metadata"] == {"error": "boom"}
    assert await store.get_document("d1", "someone-else") is None


@pytest.mark.asyncio
async def test_list_documents_is_newest_first_and_per_user():
    store = InMemoryDataStore()
    for i, user in enumerate(["u1", "u1", "u2"]):
        await store.add_document({"id": f"d{i}", "user_id": user, "created_at": f"2026-01-0{i + 1}"})
    assert [d["id"] for d in await store.list_documents("u1")] == ["d1", "d0"]
    assert await store.delete_document("d0", "u2") is False
    assert await store.delete_document("d0", "u1") is True


@pytest.mark.asyncio
async def test_latest_quiz_attempt_picks_the_newest():
    store = InMemoryDataStore()
    for i in (1, 3, 2):
        await store.add_document_quiz_attempt({"id": f"a{i}", "document_id": "d1", "user_id": "u1",
                                      "created_at": datetime(2026, 1, i)})
    assert (await store.get_latest_document_quiz_attempt("d1", "u1"))["id"] == "a3"
    assert await store.get_latest_document_quiz_attempt("d1", "u2") is None
