"""H-01-T13 — item images through the documents storage (A-06): an uploaded, scanned picture is
set on the item; 64 px and 256 px thumbnails are drawn and served by signed URLs; a file over
5 MB, a non-image or one still being scanned is refused with a message."""

from __future__ import annotations

import io
from typing import Any

import pytest
import requests
from django.test import Client
from PIL import Image

from numo9.files import storage
from numo9.files.models import Document, DocumentStatus
from numo9.items.models import Item
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.files_helpers import PDF, png
from tests.journal_helpers import people

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    with org_context(org):
        chair = Item(organisation=org, code="CH-100", name="Oak chair")
        chair.save()
    url = f"/api/v1/o/{org.public_id}/inventory/items/{chair.public_id}"
    return {"org": org, "client": client, "url": url, "chair": chair}


def document(org: Organisation, name: str, mime: str, data: bytes, **fields: Any) -> Document:
    with org_context(org):
        key = storage.new_key(org, name)
        storage.put_bytes(key, data, mime)
        made = Document(
            organisation=org,
            name=name,
            file_key=key,
            mime=mime,
            size=fields.pop("size", len(data)),
            status=fields.pop("status", DocumentStatus.CLEAN),
            **fields,
        )
        made.save()
        return made


def put(ctx: dict[str, Any], doc: Document) -> Any:
    return ctx["client"].put(
        f"{ctx['url']}/image", {"document": str(doc.public_id)}, content_type="application/json"
    )


def fetch(url: str) -> Image.Image:
    response = requests.get(url, timeout=10)
    assert response.status_code == 200
    return Image.open(io.BytesIO(response.content))


def test_set_image_draws_thumbnails_and_serves_signed_urls(ctx: dict[str, Any]) -> None:
    photo = document(ctx["org"], "chair.png", "image/png", png((800, 400)))
    response = put(ctx, photo)
    assert response.status_code == 200, response.content
    urls = response.json()["image_urls"]
    assert fetch(urls["small"]).size == (64, 32)
    assert fetch(urls["medium"]).size == (256, 128)
    assert fetch(urls["original"]).size == (800, 400)
    listed = ctx["client"].get(ctx["url"].rsplit("/", 1)[0]).json()["results"][0]
    assert listed["image"] == str(photo.public_id) and fetch(listed["thumbnail"]).size == (64, 32)
    cleared = ctx["client"].delete(f"{ctx['url']}/image").json()
    assert (cleared["image"], cleared["image_urls"]) == (None, None)


def test_refusals(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    big = document(org, "huge.jpg", "image/jpeg", png(), size=5 * 1024 * 1024 + 1)
    pdf = document(org, "spec.pdf", "application/pdf", PDF)
    scanning = document(org, "new.png", "image/png", png(), status=DocumentStatus.SCANNING)
    expected = {
        big: ("inventory.item.image_size", "huge.jpg is 5.0 MB. Item pictures can be 5 MB"),
        pdf: ("inventory.item.image_type", "spec.pdf isn't a picture"),
        scanning: ("inventory.item.image_not_ready", "new.png is still being checked"),
    }
    for doc, (_code, start) in expected.items():
        response = put(ctx, doc)
        assert response.status_code == 400
        assert response.json()["document"][0].startswith(start), response.json()
    with org_context(org):
        assert Item.objects.get(pk=ctx["chair"].pk).image is None
