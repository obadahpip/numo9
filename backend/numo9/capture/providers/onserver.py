"""The default extraction engine, ``onserver`` (E-05-T05, ADR-0012): nothing leaves Numo9's servers.

- **PDF** — each page's text layer with pdfplumber (exact words and boxes, quality 1.0); a page
  with fewer than ``MIN_TEXT_WORDS`` words is a scan: it is rendered with PDFium at 300 dpi and
  OCR'd. At most ``MAX_PAGES`` pages are read. A password-protected PDF is refused
  (``PasswordProtected``) — never sent anywhere, never retried.
- **Image** (PNG, JPEG, TIFF, HEIC) — turned upright from its EXIF orientation, then OCR'd.
- **OCR** — preprocessing: grayscale and autocontrast; **rotation** by Tesseract's orientation
  detection (OSD) when it is sure (90°, 180°, 270°); **deskew** by a projection-profile search over
  ±10° (the angle whose row-ink profile is sharpest); then Tesseract 5 with ``eng+fra`` (word boxes
  and confidences). Boxes are mapped back to the page **as the viewer shows it** (before rotation
  and deskew) so the review screen highlights the right region.
- Tesseract missing → ``ProviderUnavailable`` (retry later); slower than
  ``NUMO9_CAPTURE_OCR_TIMEOUT`` seconds per page → ``ProviderTimeout``.
"""

from __future__ import annotations

import io
import math
import re
from collections.abc import Iterator
from statistics import pvariance
from typing import Any

from django.conf import settings
from PIL import Image, ImageOps

from .base import (
    OCR,
    TEXT_LAYER,
    Box,
    ExtractionResult,
    Page,
    PasswordProtected,
    ProviderTimeout,
    ProviderUnavailable,
    UnsupportedDocument,
    Word,
    group_lines,
)

MAX_PAGES = 10
MIN_TEXT_WORDS = 5
DPI = 300
#: Images are worked on at most this size (long side, pixels).
MAX_SIDE = 3500
DESKEW_RANGE = 10.0
LANGUAGES = "eng+fra"
IMAGE_TYPES = frozenset({"image/png", "image/jpeg", "image/tiff", "image/heic", "image/heif"})


def tesseract_available() -> bool:
    try:
        import pytesseract

        pytesseract.get_tesseract_version()
    except Exception:
        return False
    return True


def _timeout() -> int:
    return int(getattr(settings, "NUMO9_CAPTURE_OCR_TIMEOUT", 60) or 60)


# ---- geometry ------------------------------------------------------------------------------


def rotate_point(
    x: float, y: float, angle: float, size: tuple[int, int], new_size: tuple[int, int]
) -> tuple[float, float]:
    """Where the pixel (x, y) of an image rotated by ``Image.rotate(angle, expand=True)`` (``size``
    → ``new_size``) was in the original: rotate back about the centres."""
    theta = math.radians(angle)
    cx, cy = new_size[0] / 2, new_size[1] / 2
    ox, oy = size[0] / 2, size[1] / 2
    dx, dy = x - cx, y - cy
    # Image.rotate turns the picture counter-clockwise on screen (y down): undo with the inverse.
    return (
        ox + dx * math.cos(theta) - dy * math.sin(theta),
        oy + dx * math.sin(theta) + dy * math.cos(theta),
    )


class Transform:
    """The rotations applied to a page image, to map OCR boxes back to the original."""

    def __init__(self, size: tuple[int, int]) -> None:
        self.original = size
        self.steps: list[tuple[float, tuple[int, int], tuple[int, int]]] = []

    def rotate(self, image: Image.Image, angle: float, *, fill: int = 255) -> Image.Image:
        if not angle:
            return image
        turned = image.rotate(angle, expand=True, fillcolor=fill, resample=Image.Resampling.BICUBIC)
        self.steps.append((angle, image.size, turned.size))
        return turned

    def back(self, x: float, y: float) -> tuple[float, float]:
        for angle, size, new_size in reversed(self.steps):
            x, y = rotate_point(x, y, angle, size, new_size)
        return x, y

    def box(self, page: int, x0: float, y0: float, x1: float, y1: float) -> Box:
        corners = [self.back(x, y) for x, y in ((x0, y0), (x1, y0), (x0, y1), (x1, y1))]
        width, height = self.original
        xs = [min(max(c[0] / width, 0.0), 1.0) for c in corners]
        ys = [min(max(c[1] / height, 0.0), 1.0) for c in corners]
        return Box(page, min(xs), min(ys), max(xs), max(ys))


# ---- preprocessing -------------------------------------------------------------------------


def _ink_profile_score(image: Image.Image) -> float:
    """How sharp the rows' ink profile is: the variance of the row means (text rows vs gaps)."""
    column = image.resize((1, image.height), Image.Resampling.BOX)
    rows = list(column.tobytes())
    return pvariance(rows) if len(rows) > 1 else 0.0


def skew_angle(image: Image.Image) -> float:
    """The angle (degrees, ``Image.rotate`` convention) that straightens the text lines: coarse
    search over ±10° by 1°, then ±1° by 0.2° — on a reduced copy."""
    small = image.convert("L")
    small.thumbnail((900, 900))
    small = ImageOps.invert(small).point(lambda v: 255 if v > 80 else 0)

    def score(angle: float) -> float:
        return _ink_profile_score(small.rotate(angle, expand=True, fillcolor=0))

    best = max((a for a in range(-int(DESKEW_RANGE), int(DESKEW_RANGE) + 1)), key=score)
    fine = [best + step / 5 for step in range(-5, 6)]
    angle = max(fine, key=score)
    return 0.0 if abs(angle) < 0.3 else round(angle, 1)


def osd_rotation(image: Image.Image) -> int:
    """Tesseract's orientation detection: degrees to turn clockwise (0 when unsure or no OSD)."""
    import pytesseract

    try:
        text = pytesseract.image_to_osd(image, config="--psm 0", timeout=_timeout())
    except RuntimeError as error:
        if "timeout" in str(error).lower():
            raise ProviderTimeout() from error
        return 0
    except pytesseract.TesseractError:
        return 0  # too few characters to tell
    rotate = re.search(r"Rotate:\s*(\d+)", text)
    confidence = re.search(r"Orientation confidence:\s*([\d.]+)", text)
    if not rotate or not confidence or float(confidence.group(1)) < 2.0:
        return 0
    return int(rotate.group(1)) % 360


def prepare(image: Image.Image) -> tuple[Image.Image, Transform, list[str]]:
    """Grayscale, bounded size, autocontrast, rotation (OSD), deskew."""
    notes: list[str] = []
    work = image.convert("L")
    if max(work.size) > MAX_SIDE:
        work.thumbnail((MAX_SIDE, MAX_SIDE))
    work = ImageOps.autocontrast(work, cutoff=1)
    transform = Transform(work.size)
    turn = osd_rotation(work)
    if turn:
        work = transform.rotate(work, -turn)
        notes.append("rotated")
    angle = skew_angle(work)
    if angle:
        work = transform.rotate(work, angle)
        notes.append("deskewed")
    return work, transform, notes


# ---- OCR -----------------------------------------------------------------------------------


def ocr_words(
    image: Image.Image, page: int, *, first_line: int = 1
) -> tuple[list[Word], float, list[str]]:
    """Words of one page image, their mean confidence (0–1) and the preprocessing notes."""
    import pytesseract

    if not tesseract_available():
        raise ProviderUnavailable("tesseract is not installed")
    work, transform, notes = prepare(image)
    try:
        data = pytesseract.image_to_data(
            work,
            lang=LANGUAGES,
            config="--psm 4 -c preserve_interword_spaces=0",
            output_type=pytesseract.Output.DICT,
            timeout=_timeout(),
        )
    except RuntimeError as error:
        if "timeout" in str(error).lower():
            raise ProviderTimeout() from error
        raise ProviderUnavailable(type(error).__name__) from error
    straight: list[tuple[Word, Box]] = []
    for i, text in enumerate(data["text"]):
        text = (text or "").strip()
        conf = float(data["conf"][i])
        if not text or conf < 0:
            continue
        left, top = float(data["left"][i]), float(data["top"][i])
        right, bottom = left + float(data["width"][i]), top + float(data["height"][i])
        width, height = work.size
        on_straight = Word(
            text,
            Box(page, left / width, top / height, right / width, bottom / height),
            conf / 100,
        )
        straight.append((on_straight, transform.box(page, left, top, right, bottom)))
    # Lines are found on the straightened image (where text rows are horizontal); the boxes kept
    # are on the page as the viewer shows it.
    viewer_box = {id(w): box for w, box in straight}
    words: list[Word] = []
    scores: list[float] = []
    for number, line in enumerate(group_lines(w for w, _box in straight), first_line):
        for w in line.words:
            words.append(Word(w.text, viewer_box[id(w)], w.confidence, number))
            scores.append(w.confidence)
    quality = sum(scores) / len(scores) if scores else 0.0
    return words, quality, notes


# ---- documents -----------------------------------------------------------------------------


def _is_password_error(error: BaseException) -> bool:
    text = f"{type(error).__name__} {error}".lower()
    return "password" in text or "encrypt" in text


def _render(data: bytes, index: int) -> Image.Image:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(data)
    try:
        image: Image.Image = pdf[index].render(scale=DPI / 72).to_pil()
        return image
    finally:
        pdf.close()


def _pdf_pages(data: bytes) -> Iterator[tuple[int, Any]]:
    import pdfplumber

    try:
        pdf = pdfplumber.open(io.BytesIO(data))
    except Exception as error:
        if _is_password_error(error):
            raise PasswordProtected() from error
        raise UnsupportedDocument(type(error).__name__) from error
    with pdf:
        try:
            pages = pdf.pages[:MAX_PAGES]
        except Exception as error:
            if _is_password_error(error):
                raise PasswordProtected() from error
            raise UnsupportedDocument(type(error).__name__) from error
        yield from enumerate(pages, 1)


def is_encrypted(data: bytes) -> bool:
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as error:
        return _is_password_error(error)
    pdf.close()
    return False


class OnServerProvider:
    key = "onserver"
    region = "onserver"

    def extract(self, data: bytes, mime: str, *, name: str = "") -> ExtractionResult:
        if mime == "application/pdf":
            return self._pdf(data)
        if mime in IMAGE_TYPES:
            return self._image(data)
        raise UnsupportedDocument(mime)

    def _pdf(self, data: bytes) -> ExtractionResult:
        if is_encrypted(data):
            raise PasswordProtected()
        result = ExtractionResult(provider=self.key, source=TEXT_LAYER, quality=1.0)
        qualities: list[float] = []
        for number, page in _pdf_pages(data):
            width, height = float(page.width), float(page.height)
            result.pages.append(Page(number, width, height))
            found = page.extract_words(keep_blank_chars=False, use_text_flow=False)
            if len(found) >= MIN_TEXT_WORDS:
                for w in found:
                    box = Box(
                        number,
                        float(w["x0"]) / width,
                        float(w["top"]) / height,
                        float(w["x1"]) / width,
                        float(w["bottom"]) / height,
                    )
                    result.words.append(Word(str(w["text"]), box, 1.0))
                qualities.append(1.0)
                continue
            words, quality, notes = ocr_words(
                _render(data, number - 1), number, first_line=number * 100_000
            )
            result.words.extend(words)
            result.notes.extend(notes)
            result.source = OCR
            qualities.append(quality)
        if not result.pages:
            raise UnsupportedDocument("no pages")
        result.quality = min(qualities) if qualities else 0.0
        result.notes = list(dict.fromkeys(result.notes))
        return result

    def _image(self, data: bytes) -> ExtractionResult:
        import pillow_heif

        pillow_heif.register_heif_opener()
        try:
            image = Image.open(io.BytesIO(data))
            if image.width * image.height > (Image.MAX_IMAGE_PIXELS or 0) > 0:
                raise UnsupportedDocument(code="capture.read.too_large")
            image.seek(0)
            upright = ImageOps.exif_transpose(image) or image
            upright.load()
        except Image.DecompressionBombError as error:
            raise UnsupportedDocument(code="capture.read.too_large") from error
        except UnsupportedDocument:
            raise
        except Exception as error:
            raise UnsupportedDocument(type(error).__name__) from error
        words, quality, notes = ocr_words(upright, 1)
        return ExtractionResult(
            provider=self.key,
            source=OCR,
            quality=quality,
            pages=[Page(1, float(upright.width), float(upright.height))],
            words=words,
            notes=notes,
        )
