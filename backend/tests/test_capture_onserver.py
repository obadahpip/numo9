"""E-05-T05 — default provider: PDF text layer (pdfplumber) + OCR (Tesseract en/fr) with
preprocessing (deskew, rotate).

Acceptance: the fixture set is processed — every document of tests/fixtures/capture (60 synthetic
receipts and bills, EN/FR: text PDFs, scanned PDFs, PNG scans turned 90/180/270°, skewed JPEG
photos) is read, text PDFs from their text layer, the others by OCR after rotation / deskew, with
the printed total among the words. Also: boxes mapped back to the page as the viewer shows it,
password-protected PDFs refused (not retried), unsupported types, Tesseract missing → retry, a
timeout → ProviderTimeout, and the full pipeline on a stored document.

The OCR tests need the tesseract binary with eng + fra (backend image, CI job); they skip with a
reason where it is missing.
"""

from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

import pytest
from PIL import Image, ImageDraw

from numo9.capture import pipeline, providers
from numo9.capture.models import JobStatus
from numo9.capture.providers import onserver
from numo9.capture.providers.base import (
    OCR,
    TEXT_LAYER,
    PasswordProtected,
    ProviderTimeout,
    ProviderUnavailable,
    UnsupportedDocument,
)
from numo9.capture.providers.onserver import OnServerProvider, Transform, tesseract_available
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.capture_helpers import document

FIXTURES = Path(__file__).parent / "fixtures" / "capture"
LABELS: dict[str, dict[str, Any]] = json.loads((FIXTURES / "labels.json").read_text("utf-8"))
MIMES = {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg"}
needs_tesseract = pytest.mark.skipif(
    not tesseract_available(), reason="tesseract (eng+fra) is not installed"
)


def mime_of(name: str) -> str:
    return MIMES[name.rsplit(".", 1)[1]]


def digits(text: str) -> str:
    return re.sub(r"\D", "", text)


@pytest.fixture(scope="module")
def read_set() -> dict[str, Any]:
    if not tesseract_available():
        pytest.skip("tesseract (eng+fra) is not installed")
    provider = OnServerProvider()
    return {
        name: provider.extract((FIXTURES / name).read_bytes(), mime_of(name), name=name)
        for name in sorted(LABELS)
    }


def test_the_set_is_labelled_and_small() -> None:
    assert len(LABELS) >= 50
    assert {label["language"] for label in LABELS.values()} == {"en", "fr"}
    assert all((FIXTURES / name).exists() for name in LABELS)
    assert sum((FIXTURES / name).stat().st_size for name in LABELS) < 1024 * 1024


@needs_tesseract
def test_the_fixture_set_is_processed(read_set: dict[str, Any]) -> None:
    for name, result in read_set.items():
        label = LABELS[name]
        expected_source = TEXT_LAYER if label["kind"] in ("invoice", "till") else OCR
        assert result.source == expected_source, name
        assert result.pages and len(result.words) >= 20, name
        assert result.quality >= 0.75, (name, result.quality)
        text = " ".join(line.text for line in result.lines())
        # the total is printed with its digits (OCR may split "56. 50"; French uses spaces)
        assert digits(label["total"]) in digits(text), name
        for word in result.words:
            box = word.box
            assert 0 <= box.x0 <= box.x1 <= 1 and 0 <= box.y0 <= box.y1 <= 1, name


@needs_tesseract
def test_turned_scans_are_rotated_and_photos_deskewed(read_set: dict[str, Any]) -> None:
    for name, label in LABELS.items():
        notes = read_set[name].notes
        if label.get("rotated"):
            assert "rotated" in notes, name
        if label["kind"] == "photo":
            assert "deskewed" in notes, name
        if label["kind"] in ("invoice", "till"):
            assert notes == [], name


@needs_tesseract
def test_lines_follow_the_printed_rows(read_set: dict[str, Any]) -> None:
    for name in ("41-scan-en.png", "45-scan-en.png", "50-photo-fr.jpg"):
        lines = [line.text for line in read_set[name].lines()]
        total = next(line for line in lines if line.upper().startswith("TOTAL"))
        assert digits(LABELS[name]["total"]) in digits(total), (name, total)


def _square_image(size: tuple[int, int], box: tuple[int, int, int, int]) -> Image.Image:
    image = Image.new("L", size, 255)
    ImageDraw.Draw(image).rectangle(box, fill=0)
    return image


@pytest.mark.parametrize("angle", [90, 180, 270, -4.5, 7])
def test_boxes_map_back_to_the_unrotated_page(angle: float) -> None:
    image = _square_image((400, 600), (100, 200, 140, 240))
    transform = Transform(image.size)
    turned = transform.rotate(image, angle)
    dark = turned.point(lambda v: 255 if v < 128 else 0).getbbox()
    assert dark is not None
    box = transform.box(1, *dark)
    assert box.x0 == pytest.approx(100 / 400, abs=0.02)
    assert box.y0 == pytest.approx(200 / 600, abs=0.02)
    assert box.x1 == pytest.approx(141 / 400, abs=0.03)
    assert box.y1 == pytest.approx(241 / 600, abs=0.03)


def test_text_layer_words_have_page_boxes() -> None:
    result = OnServerProvider().extract(
        (FIXTURES / "01-invoice-en.pdf").read_bytes(), "application/pdf"
    )
    assert result.source == TEXT_LAYER and result.quality == 1.0
    lines = result.lines()
    total = next(line for line in lines if line.text.startswith("TOTAL"))
    subtotal = next(line for line in lines if line.text.startswith("Subtotal"))
    assert total.box is not None and subtotal.box is not None and total.box.page == 1
    assert subtotal.box.y1 <= total.box.y0  # top-left origin: the total is printed lower
    assert result.pages[0].width == 612


def test_a_password_protected_pdf_is_refused() -> None:
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    for page in PdfReader(io.BytesIO((FIXTURES / "01-invoice-en.pdf").read_bytes())).pages:
        writer.add_page(page)
    writer.encrypt("secret")
    out = io.BytesIO()
    writer.write(out)
    with pytest.raises(PasswordProtected) as refused:
        OnServerProvider().extract(out.getvalue(), "application/pdf")
    assert refused.value.code == "capture.read.password" and refused.value.retry is False


def test_unsupported_and_damaged_documents() -> None:
    with pytest.raises(UnsupportedDocument):
        OnServerProvider().extract(b"a,b\n", "text/csv")
    with pytest.raises(UnsupportedDocument):
        OnServerProvider().extract(b"%PDF-1.4 broken", "application/pdf")
    with pytest.raises(UnsupportedDocument):
        OnServerProvider().extract(b"\x89PNG broken", "image/png")


def test_no_tesseract_is_a_retryable_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(onserver, "tesseract_available", lambda: False)
    with pytest.raises(ProviderUnavailable) as error:
        OnServerProvider().extract((FIXTURES / "37-scan-en.png").read_bytes(), "image/png")
    assert error.value.retry is True


@needs_tesseract
def test_a_slow_page_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    import pytesseract

    def slow(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("Tesseract process timeout")

    monkeypatch.setattr(pytesseract, "image_to_data", slow)
    with pytest.raises(ProviderTimeout) as error:
        OnServerProvider().extract((FIXTURES / "37-scan-en.png").read_bytes(), "image/png")
    assert error.value.retry is True


@needs_tesseract
@pytest.mark.django_db
def test_the_pipeline_reads_a_stored_scan(s3: str, settings: Any) -> None:
    settings.NUMO9_CAPTURE_PROVIDER = "onserver"
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    data = (FIXTURES / "50-photo-fr.jpg").read_bytes()
    item = document(org, "50-photo-fr.jpg", data, mime="image/jpeg", store=True)
    assert providers.default_key() == "onserver"
    with org_context(org):
        job = pipeline.run(pipeline.job_for(item))
    assert (job.status, job.provider) == (JobStatus.DONE, "onserver")
    assert job.raw_result["source"] == OCR and "deskewed" in job.notes
    assert len(job.raw_result["words"]) >= 20
