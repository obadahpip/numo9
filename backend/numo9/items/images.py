"""Item images (H-01-T13) through the documents storage (A-06).

The browser uploads the picture like any document (``files/uploads`` → bucket → ``finalize``:
type detected from the content, virus scan), then sets it on the item:
``PUT /api/v1/o/<org>/inventory/items/<id>/image {"document": <id>}``. Rules:

- an **image** only — PNG, JPEG, HEIC/HEIF (``inventory.item.image_type``);
- **5 MB** at most (``inventory.item.image_size``; the inbox itself takes 25 MB);
- scanned clean first (``inventory.item.image_not_ready`` while it is being checked).

Setting it draws two square-bounded JPEG thumbnails next to the file — **64 px** (lists, the
document grid) and **256 px** (the item editor) — and the item answers them as 5-minute signed
URLs (``image_urls``). ``DELETE …/image`` clears the picture (the document stays in the inbox).
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from numo9.files import storage
from numo9.files.previews import jpeg, picture
from numo9.files.services import human_size

MAX_IMAGE_SIZE = 5 * 1024 * 1024
IMAGE_MIMES = frozenset({"image/png", "image/jpeg", "image/heic", "image/heif"})
SIZES: dict[str, int] = {"small": 64, "medium": 256}


class ImageRefused(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def thumbnail_key(document: Any, size: int) -> str:
    return storage.derived_key(document.file_key, f"item-{size}.jpg")


def check(document: Any) -> None:
    if document.mime not in IMAGE_MIMES:
        raise ImageRefused(
            "inventory.item.image_type",
            _("%(name)s isn't a picture. Choose a PNG, JPEG or HEIC image.")
            % {"name": document.name},
        )
    if document.size > MAX_IMAGE_SIZE:
        raise ImageRefused(
            "inventory.item.image_size",
            _("%(name)s is %(size)s. Item pictures can be 5 MB at most: choose a smaller one.")
            % {"name": document.name, "size": human_size(document.size)},
        )
    if not document.is_clean:
        raise ImageRefused(
            "inventory.item.image_not_ready",
            _("%(name)s is still being checked. Try again in a moment.") % {"name": document.name},
        )


def make_thumbnails(document: Any) -> None:
    """Draw the 64 px and 256 px thumbnails next to the file (idempotent)."""
    data = storage.open_object(document.file_key).read()
    image = picture(data)
    for size in SIZES.values():
        storage.put_bytes(thumbnail_key(document, size), jpeg(image, (size, size)), "image/jpeg")


def set_image(item: Any, document: Any) -> Any:
    check(document)
    make_thumbnails(document)
    item.image = document
    item.save()
    return item


def clear_image(item: Any) -> Any:
    item.image = None
    item.save()
    return item


def image_urls(item: Any) -> dict[str, Any] | None:
    """Signed URLs of the item's thumbnails (and the picture itself), or None."""
    document = item.image
    if document is None or not document.is_clean:
        return None
    storage.check_key(document.organisation, document.file_key)
    urls: dict[str, Any] = {
        name: storage.signed_key_url(
            thumbnail_key(document, size), name=f"{item.code}-{size}.jpg", mime="image/jpeg"
        ).url
        for name, size in SIZES.items()
    }
    urls["original"] = storage.signed_url(document).url
    return urls
