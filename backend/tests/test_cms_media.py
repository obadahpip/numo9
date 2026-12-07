"""Q-03-T10 — media library: upload to object storage, alt text required, renditions.

Acceptance: an upload without alt text is refused (nothing stored, in the service and the admin);
a valid image is stored with its WebP renditions; the website reaches it through a redirect to a
signed address; archived images are gone from the site and from the editor's picker.
"""

from __future__ import annotations

import io

import boto3
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse
from PIL import Image

from numo9.website_cms import media, services
from numo9.website_cms.errors import CmsError
from numo9.website_cms.models import MediaAsset
from tests.cms_helpers import editor_client, example, page_with_revision

pytestmark = pytest.mark.django_db


def png(width: int = 2000, height: int = 1000) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), (250, 204, 21)).save(out, "PNG")
    return out.getvalue()


def objects(endpoint: str) -> list[str]:
    client = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id="test-access",
        aws_secret_access_key="test-secret",  # noqa: S106 — local fake S3
        region_name="us-east-1",
    )
    return sorted(
        o["Key"] for o in client.list_objects_v2(Bucket="numo9-files").get("Contents", [])
    )


def test_upload_without_alt_text_is_refused(s3: str) -> None:
    for alt in ("", "   "):
        with pytest.raises(CmsError) as refused:
            media.upload(png(), "hero.png", alt_text_en=alt, alt_text_fr="Héros")
        assert refused.value.code == "cms.media.alt_required"
    assert objects(s3) == [] and MediaAsset.objects.count() == 0


def test_upload_stores_original_and_renditions(s3: str) -> None:
    asset = media.upload(
        png(), "Hero banner.png", alt_text_en="Invoice editor", alt_text_fr="Éditeur"
    )
    assert (asset.width, asset.height, asset.content_type) == (2000, 1000, "image/png")
    assert asset.file_key.startswith("cms/") and asset.file_key.endswith("/Hero-banner.png")
    assert sorted(asset.renditions, key=int) == ["480", "960", "1600"]
    assert asset.renditions["960"]["height"] == 480
    folder = asset.file_key.rsplit("/", 1)[0]
    assert objects(s3) == sorted(
        [asset.file_key, f"{folder}/w480.webp", f"{folder}/w960.webp", f"{folder}/w1600.webp"]
    )
    small = media.upload(png(600, 300), "small.png", alt_text_en="Logo")
    assert list(small.renditions) == ["480"]  # never wider than the original


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"<svg onload='alert(1)'></svg>", "cms.media.not_an_image"),
        (b"%PDF-1.7 not an image", "cms.media.not_an_image"),
        (b"", "cms.media.too_large"),
    ],
)
def test_only_raster_images(s3: str, data: bytes, code: str) -> None:
    with pytest.raises(CmsError) as refused:
        media.upload(data, "file.svg", alt_text_en="Something")
    assert refused.value.code == code


def test_admin_upload_refuses_missing_alt_text_then_accepts(s3: str) -> None:
    browser = editor_client()
    url = reverse("admin:website_cms_mediaasset_add")
    refused = browser.post(
        url, {"image": SimpleUploadedFile("hero.png", png(), "image/png"), "alt_text_en": ""}
    )
    assert refused.status_code == 200
    assert "Describe the image in the English alt text" in refused.content.decode()
    assert MediaAsset.objects.count() == 0 and objects(s3) == []
    done = browser.post(
        url,
        {"image": SimpleUploadedFile("hero.png", png(), "image/png"), "alt_text_en": "Hero"},
    )
    assert done.status_code == 302
    asset = MediaAsset.objects.get()
    assert asset.alt_text_en == "Hero" and asset.created_by is not None
    change = reverse("admin:website_cms_mediaasset_change", args=[asset.pk])
    blank = browser.post(change, {"alt_text_en": "", "alt_text_fr": ""})
    assert blank.status_code == 200
    asset.refresh_from_db()
    assert asset.alt_text_en == "Hero"
    browser.post(
        reverse("admin:website_cms_mediaasset_changelist"),
        {"action": "archive_selected", "_selected_action": [asset.pk]},
    )
    asset.refresh_from_db()
    assert asset.archived_at is not None
    assert (
        browser.get(reverse("admin:website_cms_mediaasset_delete", args=[asset.pk])).status_code
        == 403
    )


def test_public_redirect_and_page_media_urls(s3: str) -> None:
    asset = media.upload(png(), "hero.png", alt_text_en="Invoice editor")
    revision = page_with_revision(page_blocks=[example("hero", image=str(asset.public_id))])
    services.publish(revision.page_locale)
    body = Client().get("/api/public/v1/cms/pages/en-ca/pricing/").json()
    entry = body["media"][str(asset.public_id)]
    assert entry["url"] == f"/api/public/v1/cms/media/{asset.public_id}/"
    assert [r["width"] for r in entry["renditions"]] == [480, 960, 1600]
    original = Client().get(entry["url"])
    assert original.status_code == 302 and original["Cache-Control"] == "public, max-age=240"
    assert asset.file_key in original["Location"] and "X-Amz-Expires" in original["Location"]
    wide = Client().get(entry["url"] + "?w=700")
    assert "/w960.webp" in wide["Location"]
    MediaAsset.objects.filter(pk=asset.pk).update(archived_at="2026-12-01T00:00:00Z")
    gone = Client().get(entry["url"])
    assert gone.status_code == 404 and gone.json()["code"] == "cms.media.gone"
