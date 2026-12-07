"""Media library of the website CMS (Q-03-T10): images in object storage, alt text required.

``upload(data, filename, alt_text_en=…, alt_text_fr=…)``:

- refuses an image **without English alt text** (``cms.media.alt_required``) before anything is
  stored — every image on the website is described for screen-reader users; French alt text is
  optional (English is used until it is written);
- accepts PNG, JPEG, WebP and GIF up to 10 MB, recognised from the content by Pillow (never from
  the name; SVG is refused: it can carry scripts), at most 40 megapixels;
- stores the original in the A-06 ``files`` bucket under ``cms/<yyyy>/<mm>/<random>/<name>`` and
  **renditions** — WebP copies 480, 960 and 1600 px wide (only those narrower than the original) —
  next to it, recording each width, height and key;
- records size, SHA-256, width × height.

The website shows images through ``GET /api/public/v1/cms/media/<id>/[?w=<width>]``, which
redirects (302) to a short-lived signed address of the original or the smallest rendition at
least ``w`` wide; an archived image answers 404. Images are archived, never deleted, so a past
revision that uses one can still be restored knowingly (the validation service reports it).
"""

from __future__ import annotations

import hashlib
import io
import secrets
from typing import Any

from django.http import HttpResponseRedirect
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from PIL import Image, UnidentifiedImageError
from rest_framework.request import Request
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE, requires_feature
from numo9.files.storage import put_bytes, safe_filename, signed_key_url
from numo9.i18n.errors import api_error
from numo9.rbac.drf import PUBLIC, requires_permission

from . import errors
from .audit import log
from .errors import CmsError
from .models import MediaAsset

MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 40_000_000
RENDITION_WIDTHS = (480, 960, 1600)
FORMATS = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp", "GIF": "image/gif"}
#: Browsers and CDNs may keep the redirect a little less than the signed address lives (300 s).
REDIRECT_MAX_AGE = 240


def _key(filename: str) -> str:
    now = timezone.now()
    return f"cms/{now:%Y}/{now:%m}/{secrets.token_hex(8)}/{safe_filename(filename)}"


def _resized(image: Image.Image, width: int) -> Image.Image:
    height = max(1, round(image.height * width / image.width))
    copy = image.copy()
    if copy.mode not in ("RGB", "RGBA"):
        copy = copy.convert("RGBA" if "transparency" in copy.info else "RGB")
    return copy.resize((width, height), Image.Resampling.LANCZOS)


def _encode(resized: Image.Image, image_format: str) -> bytes:
    """WebP for every browser; AVIF (Q-01-T22) — about a third smaller again — where supported."""
    out = io.BytesIO()
    if image_format == "AVIF":
        resized.save(out, "AVIF", quality=60, speed=6)
    else:
        resized.save(out, "WEBP", quality=82, method=4)
    return out.getvalue()


def upload(
    data: bytes,
    filename: str,
    *,
    alt_text_en: str,
    alt_text_fr: str = "",
    user: Any = None,
) -> MediaAsset:
    """Store an image and its renditions; refused without English alt text (nothing stored)."""
    if not alt_text_en.strip():
        raise CmsError(errors.MEDIA_ALT_REQUIRED)
    if not data or len(data) > MAX_BYTES:
        raise CmsError(errors.MEDIA_TOO_LARGE, max=MAX_BYTES // (1024 * 1024))
    try:
        probe = Image.open(io.BytesIO(data))
        image_format = probe.format or ""
        probe.verify()
        image = Image.open(io.BytesIO(data))
        if image.width * image.height > MAX_PIXELS:
            raise CmsError(errors.MEDIA_NOT_AN_IMAGE)
        image.load()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise CmsError(errors.MEDIA_NOT_AN_IMAGE) from None
    if image_format not in FORMATS:
        raise CmsError(errors.MEDIA_NOT_AN_IMAGE)
    key = _key(filename)
    put_bytes(key, data, FORMATS[image_format])
    renditions: dict[str, Any] = {}
    for width in RENDITION_WIDTHS:
        if width >= image.width:
            continue
        resized = _resized(image, width)
        folder = key.rsplit("/", 1)[0]
        webp, avif = _encode(resized, "WEBP"), _encode(resized, "AVIF")
        put_bytes(f"{folder}/w{width}.webp", webp, "image/webp")
        put_bytes(f"{folder}/w{width}.avif", avif, "image/avif")
        renditions[str(width)] = {
            "key": f"{folder}/w{width}.webp",
            "height": resized.height,
            "size": len(webp),
            "avif_key": f"{folder}/w{width}.avif",
            "avif_size": len(avif),
        }
    asset = MediaAsset.objects.create(
        file_key=key,
        filename=filename[:255],
        content_type=FORMATS[image_format],
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        width=image.width,
        height=image.height,
        alt_text_en=alt_text_en.strip(),
        alt_text_fr=alt_text_fr.strip(),
        renditions=renditions,
        created_by=user,
    )
    log(
        "cms.media.uploaded",
        asset,
        user=user,
        meta={"size": asset.size, "width": asset.width, "height": asset.height},
    )
    return asset


def public_path(asset: MediaAsset, width: int | None = None, image_format: str = "") -> str:
    base = f"/api/public/v1/cms/media/{asset.public_id}/"
    if not width:
        return base
    return f"{base}?w={width}&type=avif" if image_format == "avif" else f"{base}?w={width}"


def url_entry(asset: MediaAsset) -> dict[str, Any]:
    """The addresses the public API adds to each media entry (``public.MEDIA_URL_BUILDERS``).

    Each rendition has its WebP address and, for images uploaded since Q-01-T22, an AVIF one.
    """
    renditions = []
    for w in sorted(asset.renditions, key=int):
        entry: dict[str, Any] = {"width": int(w), "url": public_path(asset, int(w))}
        if asset.renditions[w].get("avif_key"):
            entry["avif_url"] = public_path(asset, int(w), "avif")
        renditions.append(entry)
    return {"url": public_path(asset), "renditions": renditions}


def pick(asset: MediaAsset, wanted: int | None, image_format: str = "") -> tuple[str, str]:
    """(key, type) of the smallest rendition at least ``wanted`` wide, else the original.

    ``image_format="avif"`` picks that rendition's AVIF copy when it has one (WebP otherwise).
    """
    if wanted:
        for width in sorted(asset.renditions, key=int):
            if int(width) >= wanted:
                rendition = asset.renditions[width]
                if image_format == "avif" and rendition.get("avif_key"):
                    return rendition["avif_key"], "image/avif"
                return rendition["key"], "image/webp"
    return asset.file_key, asset.content_type


class PublicMediaView(APIView):
    authentication_classes: list[type] = []  # website images: the same for everyone

    @requires_permission(PUBLIC)
    @requires_feature(CORE)  # the public website content: no organisation, no product
    @extend_schema(
        operation_id="public_cms_media",
        summary="Website image: redirect to a short-lived signed address (original or rendition)",
        parameters=[
            OpenApiParameter("w", OpenApiTypes.INT, description="Wanted width (px)"),
            OpenApiParameter("type", OpenApiTypes.STR, description="avif: the AVIF rendition"),
        ],
        responses={302: None},
        auth=[],
    )
    def get(self, request: Request, public_id: str) -> HttpResponseRedirect:
        asset = MediaAsset.objects.filter(public_id=public_id, archived_at__isnull=True).first()
        if asset is None:
            raise api_error(errors.MEDIA_NOT_FOUND_PUBLIC)
        width_text = request.query_params.get("w", "")
        key, mime = pick(
            asset,
            int(width_text) if width_text.isdigit() else None,
            request.query_params.get("type", ""),
        )
        signed = signed_key_url(key, name=asset.filename, mime=mime)
        response = HttpResponseRedirect(signed.url)
        response["Cache-Control"] = f"public, max-age={REDIRECT_MAX_AGE}"
        return response
