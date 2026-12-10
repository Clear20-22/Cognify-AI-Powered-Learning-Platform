"""S6: OCR for scanned PDFs (English + Bangla)."""

import os
import shutil

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.pdfReader import extract_pdf
from app.pdfReader.extract_pdf import extract_text_from_document, get_ocr_languages, get_ocr_status

BANGLA_FONTS = [
    "/System/Library/Fonts/Supplemental/Bangla MN.ttc",
    "/System/Library/Fonts/KohinoorBangla.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf",
    "/usr/share/fonts/truetype/lohit-bengali/Lohit-Bengali.ttf",
]

pytestmark_ocr = pytest.mark.skipif(
    not (extract_pdf.OCR_AVAILABLE and shutil.which("tesseract")),
    reason="Tesseract / pytesseract not installed",
)


def _scanned_pdf(path, lines, font_path=None, size=56):
    """A PDF whose page is only an image of the text (what a scan looks like)."""
    img = Image.new("RGB", (1700, 400), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default(size)
    for i, line in enumerate(lines):
        draw.text((60, 60 + i * 110), line, fill="black", font=font)
    img.save(path, "PDF", resolution=200.0)


@pytest.fixture(autouse=True)
def _fresh_language_cache():
    extract_pdf._ocr_languages_cache = None
    yield
    extract_pdf._ocr_languages_cache = None


@pytestmark_ocr
def test_scanned_english_pdf_is_read_by_ocr(tmp_path):
    pdf = tmp_path / "scan.pdf"
    _scanned_pdf(pdf, ["Binary search halves the array", "Hash tables use buckets"])
    pages = []
    text = extract_text_from_document(str(pdf), pages_out=pages)
    low = text.lower()
    assert "binary" in low and "hash" in low
    assert len(pages) == 1 and "binary" in pages[0].lower()


@pytestmark_ocr
def test_scanned_bangla_pdf_is_read_by_ocr(tmp_path):
    font = next((f for f in BANGLA_FONTS if os.path.exists(f)), None)
    if font is None or "ben" not in (get_ocr_languages() or ""):
        pytest.skip("no Bangla font or Tesseract 'ben' data available")
    pdf = tmp_path / "bangla.pdf"
    _scanned_pdf(pdf, ["বাংলাদেশের রাজধানী ঢাকা"], font_path=font, size=64)
    text = extract_text_from_document(str(pdf))
    # exact shaping can vary; the key Bangla words should be recognised
    assert "ঢাকা" in text or "রাজধানী" in text, text


@pytestmark_ocr
def test_ocr_budget_limits_pages(tmp_path, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "OCR_MAX_PAGES", 1)
    imgs = []
    for word in ("Alpha lecture notes", "Beta lecture notes"):
        img = Image.new("RGB", (1700, 300), "white")
        ImageDraw.Draw(img).text((60, 60), word, fill="black", font=ImageFont.load_default(56))
        imgs.append(img)
    pdf = tmp_path / "two.pdf"
    imgs[0].save(pdf, "PDF", resolution=200.0, save_all=True, append_images=imgs[1:])
    pages = []
    extract_text_from_document(str(pdf), pages_out=pages)
    assert len(pages) == 2
    assert "alpha" in pages[0].lower() and pages[1] == ""  # second page over the budget


def test_missing_languages_are_skipped_not_fatal(monkeypatch):
    if not extract_pdf.OCR_AVAILABLE:
        pytest.skip("pytesseract not installed")
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "OCR_LANGUAGES", "eng+zzz")
    monkeypatch.setattr(extract_pdf.pytesseract, "get_languages", lambda config="": ["eng", "osd"])
    assert get_ocr_languages() == "eng"


def test_ocr_disabled_when_tesseract_binary_missing(monkeypatch):
    if not extract_pdf.OCR_AVAILABLE:
        pytest.skip("pytesseract not installed")

    def boom(config=""):
        raise RuntimeError("tesseract is not installed")

    monkeypatch.setattr(extract_pdf.pytesseract, "get_languages", boom)
    assert get_ocr_languages() is None
    assert get_ocr_status() == {"available": False, "languages": []}


def test_health_reports_ocr_status(test_client):
    data = test_client.get("/health").json()
    assert set(data["ocr"]) == {"available", "languages"}
