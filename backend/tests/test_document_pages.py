"""S5: per-page text is kept so answers can cite page / slide numbers."""

from unittest.mock import patch

import pytest
from pptx import Presentation

from app.pdfReader.extract_pdf import extract_text_from_document
from app.db.init_db import InMemoryDataStore
from app.services import document_service
from app.services.document_service import DocumentService


def _make_pdf(path, page_texts):
    """Write a minimal valid PDF with one text line per page ('' = blank page)."""
    objs = []
    n = len(page_texts)
    kids = " ".join(f"{3 + i * 2} 0 R" for i in range(n))
    objs.append("<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {n} >>")
    for i, text in enumerate(page_texts):
        content_id = 4 + i * 2
        objs.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {content_id} 0 R "
            "/Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> >>"
        )
        stream = f"BT /F1 14 Tf 72 700 Td ({text}) Tj ET" if text else ""
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    out = "%PDF-1.4\n"
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n"
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    path.write_bytes(out.encode("latin-1"))


def test_pdf_pages_out_keeps_numbering_including_blank_pages(tmp_path):
    pdf = tmp_path / "doc.pdf"
    _make_pdf(pdf, ["Alpha lecture about sorting algorithms", "", "Gamma lecture about graph traversal"])
    pages = []
    text = extract_text_from_document(str(pdf), pages_out=pages)
    assert len(pages) == 3
    assert "sorting" in pages[0] and pages[1] == "" and "graph" in pages[2]
    assert "sorting" in text and "graph" in text  # whole-text behaviour unchanged


def test_pptx_pages_out_has_one_entry_per_slide(tmp_path):
    prs = Presentation()
    for title in ("Intro to recursion", None, "Dynamic programming basics"):
        slide = prs.slides.add_slide(prs.slide_layouts[5])
        if title:
            slide.shapes.title.text = title
    path = tmp_path / "deck.pptx"
    prs.save(path)
    pages = []
    extract_text_from_document(str(path), pages_out=pages)
    assert len(pages) == 3
    assert "recursion" in pages[0] and pages[1] == "" and "Dynamic" in pages[2]


def test_extraction_without_pages_out_still_works(tmp_path):
    pdf = tmp_path / "doc.pdf"
    _make_pdf(pdf, ["Only page of the document"])
    assert "Only page" in extract_text_from_document(str(pdf))


# ---- service: storing and reading page texts --------------------------------

async def _service(doc):
    store = InMemoryDataStore()
    svc = DocumentService(store)
    file_id = await store.store_document_file("a.pdf", b"%PDF-1.4", {})
    await store.add_document({"user_id": "u1", "file_size": 8, "created_at": "2026-01-01",
                              "gridfs_id": file_id, **doc})
    return svc, store


@pytest.mark.asyncio
async def test_process_document_stores_page_texts():
    svc, store = await _service({"id": "d1", "file_type": "pdf", "filename": "a.pdf"})

    def fake_extract(path, purngre=20, pages_out=None):
        pages_out.extend(["First page text here", "", "Third page text here"])
        return "First page text here\n\nThird page text here"

    with patch.object(document_service, "extract_text_from_document", side_effect=fake_extract):
        await svc._process_document("d1", (await store.get_document("d1"))["gridfs_id"])
    saved = await store.get_document("d1")
    assert saved["processing_status"] == "completed"
    assert saved["page_texts"] == ["First page text here", "", "Third page text here"]


@pytest.mark.asyncio
async def test_passages_carry_page_numbers_and_skip_blank_pages():
    svc, _ = await _service({"id": "d1", "file_type": "pdf", "filename": "a.pdf",
                             "processing_status": "completed", "extracted_text": "x",
                             "page_texts": ["Page one text", "", "Page three text"]})
    passages = await svc.get_document_passages("d1", "u1")
    assert [(p["page"], p["text"]) for p in passages] == [(1, "Page one text"), (3, "Page three text")]


@pytest.mark.asyncio
async def test_old_documents_without_page_texts_still_work():
    svc, _ = await _service({"id": "d1", "file_type": "pdf", "filename": "a.pdf",
                             "processing_status": "completed",
                             "extracted_text": "Whole document text without pages"})
    passages = await svc.get_document_passages("d1", "u1")
    assert passages and all(p["page"] is None for p in passages)


@pytest.mark.asyncio
async def test_long_page_is_split_but_keeps_its_page_number():
    long_page = "\n\n".join(f"Paragraph {i} " + "word " * 200 for i in range(10))
    svc, _ = await _service({"id": "d1", "file_type": "pdf", "filename": "a.pdf",
                             "processing_status": "completed", "extracted_text": "x",
                             "page_texts": ["short", long_page]})
    passages = await svc.get_document_passages("d1", "u1", chunk_size=1500)
    assert [p["page"] for p in passages].count(2) > 1
