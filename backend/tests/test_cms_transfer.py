"""Q-03-T12 — cms_import (initial page set) and cms_export JSON.

Acceptance: round-trip identical — importing the shipped page set and exporting gives the same
JSON; export → import → export of edited content is identical and writes nothing the second time;
an invalid file imports nothing.
"""

from __future__ import annotations

import json
from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from django.core.management import CommandError, call_command
from django.test import Client

from numo9.website_cms import services
from numo9.website_cms.management.commands.cms_import import SEED
from numo9.website_cms.models import FAQItem, Page, PageLocale, PageRevision
from numo9.website_cms.transfer import ImportRefused, export_data, import_data
from tests.cms_helpers import example, page_with_revision

pytestmark = pytest.mark.django_db


def exported() -> dict[str, Any]:
    out = StringIO()
    call_command("cms_export", stdout=out)
    loaded: dict[str, Any] = json.loads(out.getvalue())
    return loaded


def test_initial_page_set_round_trips_identically() -> None:
    out = StringIO()
    call_command("cms_import", stdout=out)
    assert (
        "15 pages created, 15 revisions saved, 10 published, 4 FAQ items, 2 blog posts written"
        in out.getvalue()
    )
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    assert exported() == seed
    assert (
        SEED.read_text(encoding="utf-8")
        == json.dumps(exported(), indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    )
    note = PageRevision.objects.filter(page_locale__page__key="home").get().note
    assert note == "Initial page set: placeholder copy for client review"
    # legal pages stay drafts until the client's text arrives; the home page is live
    assert Client().get("/api/public/v1/cms/pages/en-ca/legal-privacy/").status_code == 404
    home = Client().get("/api/public/v1/cms/pages/en-ca/home/").json()
    assert home["blocks"][0]["type"] == "hero"
    pricing = Client().get("/api/public/v1/cms/pages/en-ca/pricing/").json()
    assert len(pricing["faq_topics"]["pricing"]) == 4


def test_reimport_changes_nothing() -> None:
    call_command("cms_import", stdout=StringIO())
    revisions = PageRevision.objects.count()
    report = import_data(json.loads(SEED.read_text(encoding="utf-8")))
    assert (report.pages_created, report.revisions_saved, report.published) == (0, 0, 0)
    assert report.unchanged == 15 and PageRevision.objects.count() == revisions
    assert FAQItem.objects.count() == 4


def test_edited_content_export_import_export(tmp_path: Path) -> None:
    first = page_with_revision(page_blocks=[example("hero"), example("faq")])
    services.publish(first.page_locale)
    page_with_revision(page_blocks=[example("cta")], title="Next pricing")  # unpublished change
    page_with_revision(
        key="about",
        slug="a-propos",
        locale="fr-ca",
        title="À propos",
        page_blocks=[example("rich_text")],
    )
    before = export_data()
    pricing = before["pages"][1]
    assert pricing["key"] == "pricing" and pricing["locales"][0]["published"] is False
    assert pricing["locales"][0]["title"] == "Next pricing"
    file = tmp_path / "cms.json"
    call_command("cms_export", output=str(file), stderr=StringIO())
    report = import_data(json.loads(file.read_text(encoding="utf-8")))
    assert report.revisions_saved == 0 and report.unchanged == 2
    assert export_data() == before


def test_import_into_another_environment_writes_through_the_services() -> None:
    data = {
        "format": "numo9-cms",
        "version": 1,
        "pages": [
            {
                "key": "landing-spring",
                "kind": "landing",
                "locales": [
                    {
                        "locale": "en-ca",
                        "slug": "spring",
                        "title": "Spring offer",
                        "meta_title": "",
                        "meta_description": "",
                        "blocks": [example("rich_text", html="<p>Hi<script>x</script></p>")],
                        "published": True,
                    }
                ],
            }
        ],
        "faq": [],
        "blog": [],
        "media": [],
    }
    import_data(data)
    loc = PageLocale.objects.get(slug="spring")
    assert loc.published_revision is not None
    assert loc.published_revision.blocks[0]["data"]["html"] == "<p>Hi</p>"  # sanitised


def test_invalid_file_imports_nothing(tmp_path: Path) -> None:
    good = json.loads(SEED.read_text(encoding="utf-8"))
    bad_block = example("hero")
    del bad_block["data"]["heading"]
    good["pages"][-1]["locales"][0]["blocks"] = [bad_block]
    with pytest.raises(ImportRefused, match="Add the heading"):
        import_data(good)
    assert Page.objects.count() == 0 and FAQItem.objects.count() == 0
    with pytest.raises(ImportRefused):
        import_data({"format": "other"})
    with pytest.raises(ImportRefused):
        import_data({"format": "numo9-cms", "version": 9})
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    with pytest.raises(CommandError, match="Can't read"):
        call_command("cms_import", str(broken), stdout=StringIO())


def test_initial_page_set_has_content_for_every_page() -> None:
    """Q-01-T25: every website page has content; placeholders are marked for client review."""
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    pages = {p["key"]: p["locales"][0] for p in seed["pages"]}
    for code in ("accounting", "tax", "payroll", "inventory", "finance"):
        blocks = [b["type"] for b in pages[f"products-{code}"]["blocks"]]
        assert blocks == ["hero", "product_highlight", "feature_grid", "faq", "cta"], code
    for doc in ("terms", "privacy", "acceptable-use", "cookies", "security"):
        legal = pages[f"legal-{doc}"]
        html = legal["blocks"][0]["data"]["html"]
        assert not legal["published"], doc  # legal text is never live before the client approves
        assert "Draft for client review" in html and html.count("<h2>") >= 2, doc
    for key in ("about", "contact"):
        assert pages[key]["published"]
        assert "for client review" in pages[key]["blocks"][0]["data"]["html"]
    assert len(seed["blog"]) == 2
    assert all(
        p["status"] == "published" and "written for client review" in p["body"]
        for p in seed["blog"]
    )
    call_command("cms_import", stdout=StringIO())
    client = Client()
    assert client.get("/api/public/v1/cms/pages/en-ca/contact/").status_code == 200
    assert client.get("/api/public/v1/cms/pages/en-ca/legal-terms/").status_code == 404
    listing = client.get("/api/public/v1/cms/blog/en-ca/").json()
    assert [p["slug"] for p in listing["results"]] == [
        "gst-hst-filing-frequency",
        "revise-invoices-instead-of-voiding",
    ]
    assert PageRevision.objects.filter(page_locale__page__key="contact").get().note == (
        "Initial page set: placeholder copy for client review"
    )
