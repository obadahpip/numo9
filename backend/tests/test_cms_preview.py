"""Q-03-T08 (backend part) — preview: a signed token opens the latest revision; the public API
never does.

Acceptance: the editor sees the draft (the editor's preview link carries a token that returns
the latest revision), the public does not (published API unchanged; no / forged / expired token
→ 404); preview answers are never cached and not indexable.
"""

from __future__ import annotations

import datetime as dt
from urllib.parse import parse_qs, urlparse

import pytest
from django.test import Client
from django.urls import reverse
from freezegun import freeze_time

from numo9.website_cms import preview, services
from tests.cms_helpers import editor_client, example, page_with_revision

pytestmark = pytest.mark.django_db
PREVIEW = "/api/public/v1/cms/preview/"


def test_editor_sees_the_draft_public_does_not(settings: object) -> None:
    first = page_with_revision(title="Pricing")
    services.publish(first.page_locale)
    draft = page_with_revision(title="Pricing (draft)", page_blocks=[example("rich_text")])
    loc = draft.page_locale
    token = preview.make_token(loc)
    answer = Client().get(PREVIEW, {"token": token})
    assert answer.status_code == 200
    body = answer.json()
    assert (body["title"], body["version"], body["preview"]) == ("Pricing (draft)", 2, True)
    assert body["status"] == "published" and body["blocks"][0]["type"] == "rich_text"
    assert answer["Cache-Control"] == "no-store"
    assert answer["X-Robots-Tag"] == "noindex, nofollow"
    public = Client().get("/api/public/v1/cms/pages/en-ca/pricing/").json()
    assert public["title"] == "Pricing" and "preview" not in public


def test_never_published_page_previews_but_stays_private() -> None:
    draft = page_with_revision(key="new-page", slug="new-page", title="Coming soon")
    assert Client().get("/api/public/v1/cms/pages/en-ca/new-page/").status_code == 404
    token = preview.make_token(draft.page_locale)
    assert Client().get(PREVIEW, {"token": token}).json()["title"] == "Coming soon"


def test_missing_forged_or_expired_token() -> None:
    draft = page_with_revision()
    for token in ("", "nonsense", preview.make_token(draft.page_locale) + "x"):
        response = Client().get(PREVIEW, {"token": token})
        assert response.status_code == 404
        assert response.json()["code"] == "cms.preview.expired"
    with freeze_time(dt.datetime.now(dt.UTC) - dt.timedelta(hours=2)):
        old = preview.make_token(draft.page_locale)
    assert Client().get(PREVIEW, {"token": old}).status_code == 404


def test_editor_screen_links_the_preview(settings: object) -> None:
    settings.NUMO9_WEBSITE_URL = "https://www.numo9.test"  # type: ignore[attr-defined]
    draft = page_with_revision()
    url = reverse("admin:website_cms_page_locale", args=[draft.page_locale.page_id, "en-ca"])
    html = editor_client().get(url).content.decode()
    assert 'data-testid="cms-preview"' in html
    start = html.index("https://www.numo9.test/api/cms/preview?token=")
    link = html[start : html.index('"', start)].replace("&amp;", "&")
    token = parse_qs(urlparse(link).query)["token"][0]
    assert preview.read_token(token) == draft.page_locale
