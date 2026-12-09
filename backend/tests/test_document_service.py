"""FR-DOC-03: uploads with no extractable text must end as Failed."""

import io
import pytest
from unittest.mock import MagicMock, patch

from app.db.init_db import InMemoryDataStore
from app.services import document_service
from app.services.document_service import DocumentService, NO_TEXT_MESSAGE


async def _service(doc):
    """DocumentService on the real in-memory store, with the record and its file saved."""
    store = InMemoryDataStore()
    svc = DocumentService(store)
    file_id = await store.store_document_file(doc.get("filename", "x.pdf"), b"%PDF-1.4", {})
    record = {"user_id": "u1", "file_size": 8, "created_at": "2026-01-01", "gridfs_id": file_id, **doc}
    await store.add_document(record)
    return svc, store


async def _saved(store, doc_id="d1"):
    return await store.get_document(doc_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("text", ["", "   \n\t ", "ab"])
async def test_no_text_marks_failed(text):
    svc, store = await _service({"id": "d1", "file_type": "pdf", "filename": "scan.pdf"})
    with patch.object(document_service, "extract_text_from_document", return_value=text):
        await svc._process_document("d1", (await _saved(store))["gridfs_id"])
    doc = await _saved(store)
    assert doc["processing_status"] == "failed"
    assert doc["metadata"]["error"] == NO_TEXT_MESSAGE
    assert doc["metadata"]["error_type"] == "NoExtractableTextError"
    assert not doc.get("extracted_text")


@pytest.mark.asyncio
async def test_text_still_completes():
    svc, store = await _service({"id": "d1", "file_type": "pdf", "filename": "ok.pdf"})
    with patch.object(document_service, "extract_text_from_document",
                      return_value="Real lecture content about algorithms."):
        await svc._process_document("d1", (await _saved(store))["gridfs_id"])
    doc = await _saved(store)
    assert doc["processing_status"] == "completed"
    assert doc["extracted_text"].startswith("Real lecture")


def test_upload_limit_comes_from_single_setting(test_client, monkeypatch):
    """S3: backend check and the /upload-limit endpoint share DOCUMENT_MAX_UPLOAD_MB."""
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "DOCUMENT_MAX_UPLOAD_MB", 7)
    assert test_client.get("/api/documents/upload-limit").json() == {"max_upload_mb": 7}
    assert DocumentService(MagicMock()).max_file_size == 7 * 1024 * 1024
