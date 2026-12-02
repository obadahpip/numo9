"""Page images of a captured document for the review viewer (E-05-T15).

``page_image(data, mime, number)`` → a JPEG of page ``number`` (1-based) at most 1,600 px on its
long side, or None when there is no such page: PDF pages rendered with PDFium (as the reader saw
them before any rotation), images turned upright from their EXIF orientation (as the on-server
reader's boxes are expressed). Nothing is stored: the page is drawn on request.
"""

from __future__ import annotations

import io

from PIL import Image, ImageOps

SIZE = 1600
MAX_PAGES = 10


def _jpeg(image: Image.Image) -> bytes:
    copy = image.convert("RGB")
    copy.thumbnail((SIZE, SIZE))
    out = io.BytesIO()
    copy.save(out, "JPEG", quality=82, optimize=True)
    return out.getvalue()


def page_image(data: bytes, mime: str, number: int) -> bytes | None:
    if number < 1 or number > MAX_PAGES:
        return None
    if mime == "application/pdf":
        import pypdfium2 as pdfium

        try:
            pdf = pdfium.PdfDocument(data)
        except pdfium.PdfiumError:
            return None
        try:
            if number > len(pdf):
                return None
            page = pdf[number - 1]
            scale = min(4.0, SIZE / max(page.get_width() or 1, page.get_height() or 1))
            return _jpeg(page.render(scale=scale).to_pil())
        finally:
            pdf.close()
    if mime.startswith("image/"):
        if number != 1:
            return None
        import pillow_heif

        pillow_heif.register_heif_opener()
        try:
            image = Image.open(io.BytesIO(data))
            image.seek(0)
            return _jpeg(ImageOps.exif_transpose(image) or image)
        except Exception:
            return None
    return None
