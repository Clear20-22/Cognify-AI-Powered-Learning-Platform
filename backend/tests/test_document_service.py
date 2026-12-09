"""FR-DOC-03: uploads with no extractable text must end as Failed."""

import io
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services import document_service
from app.services.document_service import DocumentService, NO_TEXT_MESSAGE


def _service(doc):
    store = MagicMock()
    db = store.db
    db.documents.find_one = AsyncMock(return_value=doc)
    db.documents.update_one = AsyncMock()
    svc = DocumentService(store)
    stream = MagicMock()
    stream.read = AsyncMock(side_effect=[b"%PDF", b""])
    svc.fs = MagicMock()
    svc.fs.open_download_stream = AsyncMock(return_value=stream)
    return svc, db


def _final_set(db):
    return db.documents.update_one.await_args_list[-1].args[1]["$set"]


@pytest.mark.asyncio
@pytest.mark.parametrize("text", ["", "   \n\t ", "ab"])
async def test_no_text_marks_failed(text):
    svc, db = _service({"id": "d1", "file_type": "pdf", "filename": "scan.pdf"})
    with patch.object(document_service, "extract_text_from_document", return_value=text):
        await svc._process_document("d1", "gfs1")
    result = _final_set(db)
    assert result["processing_status"] == "failed"
    assert result["metadata.error"] == NO_TEXT_MESSAGE
    assert result["metadata.error_type"] == "NoExtractableTextError"
    assert "extracted_text" not in result


@pytest.mark.asyncio
async def test_text_still_completes():
    svc, db = _service({"id": "d1", "file_type": "pdf", "filename": "ok.pdf"})
    with patch.object(document_service, "extract_text_from_document",
                      return_value="Real lecture content about algorithms."):
        await svc._process_document("d1", "gfs1")
    result = _final_set(db)
    assert result["processing_status"] == "completed"
    assert result["extracted_text"].startswith("Real lecture")


def test_upload_limit_comes_from_single_setting(test_client, monkeypatch):
    """S3: backend check and the /upload-limit endpoint share DOCUMENT_MAX_UPLOAD_MB."""
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "DOCUMENT_MAX_UPLOAD_MB", 7)
    assert test_client.get("/api/documents/upload-limit").json() == {"max_upload_mb": 7}
    assert DocumentService(MagicMock()).max_file_size == 7 * 1024 * 1024
