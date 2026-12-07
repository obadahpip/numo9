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
from numo9.website_cms.models import ContentStatus, FAQItem, Page, PageLocale, PageRevision
from numo9.website_cms.transfer import ImportRefused, export_data, import_data
from tests.cms_helpers import example, page_with_revision

pytestmark = pytest.mark.django_db

LEGAL = ("terms", "privacy", "acceptable-use", "cookies", "security")


def exported() -> dict[str, Any]:
    out = StringIO()
    call_command("cms_export", stdout=out)
    loaded: dict[str, Any] = json.loads(out.getvalue())
    return loaded


def test_initial_page_set_round_trips_identically() -> None:
    out = StringIO()
    call_command("cms_import", stdout=out)
    assert (
        # X-03-T06: French versions of the 10 non-legal pages (published like the English ones),
        # of the 4 pricing FAQ items and of the 2 articles; X-03-T07: the 5 French legal drafts
        "15 pages created, 30 revisions saved, 20 published, 8 FAQ items, 4 blog posts written"
        in out.getvalue()
    )
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    assert exported() == seed
    assert (
        SEED.read_text(encoding="utf-8")
        == json.dumps(exported(), indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    )
    note = (
        PageRevision.objects.filter(page_locale__page__key="home", page_locale__locale="en-ca")
        .get()
        .note
    )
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
    assert report.unchanged == 30 and PageRevision.objects.count() == revisions
    assert FAQItem.objects.count() == 8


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
    english = [p for p in seed["blog"] if p["locale"] == "en-ca"]
    assert len(english) == 2
    assert all(
        p["status"] == "published" and "written for client review" in p["body"] for p in english
    )
    # X-03-T06: their French versions are marked the same way
    french = [p for p in seed["blog"] if p["locale"] == "fr-ca"]
    assert len(french) == 2
    assert all("rédigé pour la révision du client" in p["body"] for p in french)
    call_command("cms_import", stdout=StringIO())
    client = Client()
    assert client.get("/api/public/v1/cms/pages/en-ca/contact/").status_code == 200
    assert client.get("/api/public/v1/cms/pages/en-ca/legal-terms/").status_code == 404
    listing = client.get("/api/public/v1/cms/blog/en-ca/").json()
    assert [p["slug"] for p in listing["results"]] == [
        "gst-hst-filing-frequency",
        "revise-invoices-instead-of-voiding",
    ]
    contact = PageRevision.objects.filter(page_locale__page__key="contact")
    assert contact.count() == 2  # English + French (X-03-T06)
    assert contact.filter(page_locale__locale="en-ca").get().note == (
        "Initial page set: placeholder copy for client review"
    )


def test_initial_page_set_has_french_copy_linked_to_english() -> None:
    """X-03-T06: the French site copy — every non-legal page, the pricing FAQ and the articles."""
    call_command("cms_import", stdout=StringIO())
    browser = Client()
    for slug in (
        "home",
        "pricing",
        "for-accountants",
        "about",
        "contact",
        *(f"products-{c}" for c in ("accounting", "tax", "payroll", "inventory", "finance")),
    ):
        fr = browser.get(f"/api/public/v1/cms/pages/fr-ca/{slug}/")
        assert fr.status_code == 200, slug
        body = fr.json()
        assert body["alternates"] == [{"locale": "en-ca", "slug": slug}]
        en = browser.get(f"/api/public/v1/cms/pages/en-ca/{slug}/").json()
        assert [b["type"] for b in body["blocks"]] == [b["type"] for b in en["blocks"]]
        assert body["blocks"] != en["blocks"] and body["title"]  # own French content
    products = browser.get("/api/public/v1/cms/pages/fr-ca/products-inventory/").json()
    assert products["title"] == "Inventaire"
    assert products["blocks"][0]["data"]["primary_cta"]["label"] == "Essai gratuit de 30 jours"
    accountants = browser.get("/api/public/v1/cms/pages/fr-ca/for-accountants/").json()
    assert accountants["blocks"][0]["data"]["primary_cta"]["label"] == (
        "Créer un compte comptable gratuit"
    )
    pricing = browser.get("/api/public/v1/cms/pages/fr-ca/pricing/").json()
    assert pricing["title"] == "Forfaits et tarifs"
    assert [q["question"] for q in pricing["faq_topics"]["pricing"]][0] == (
        "Les comptables paient-ils pour Numo9?"
    )
    articles = browser.get("/api/public/v1/cms/blog/fr-ca/").json()["results"]
    assert {a["slug"] for a in articles} == {
        "frequence-declaration-tps-tvh",
        "reviser-factures-plutot-qu-annuler",
    }


def test_french_legal_pages_are_complete_drafts_pending_client_approval() -> None:
    """X-03-T07: terms, privacy (PIPEDA / Law 25 notice), cookies, acceptable use and security in
    French — complete text without placeholders, marked as a draft, never live before approval."""
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    legal = {
        p["key"]: {loc["locale"]: loc for loc in p["locales"]}
        for p in seed["pages"]
        if p["kind"] == "legal"
    }
    assert set(legal) == {f"legal-{d}" for d in LEGAL}
    for key, versions in legal.items():
        fr = versions["fr-ca"]
        html = fr["blocks"][0]["data"]["html"]
        assert fr["slug"] == versions["en-ca"]["slug"] == key  # same page, linked translation
        assert not fr["published"], key
        assert "Ébauche en attente de l’approbation juridique du client" in html, key
        assert "[" not in html and "Profitex" not in html, key  # placeholder-free
        assert html.count("<h2>") >= 2, key
    assert legal["legal-terms"]["fr-ca"]["title"] == "Conditions d’utilisation"
    privacy = legal["legal-privacy"]["fr-ca"]["blocks"][0]["data"]["html"]
    for required in (
        "LPRPDE",
        "Loi 25",
        "Responsable de la protection des renseignements personnels",
        "retirer votre consentement",
        "évaluation des facteurs relatifs à la vie privée",
        "Incidents de confidentialité",
    ):
        assert required in privacy, required
    assert "témoin" in legal["legal-cookies"]["fr-ca"]["blocks"][0]["data"]["html"]
    call_command("cms_import", stdout=StringIO())
    browser = Client()
    for key in legal:
        # not on the site until the client approves (then: publish both languages)
        assert browser.get(f"/api/public/v1/cms/pages/fr-ca/{key}/").status_code == 404
        loc = PageLocale.objects.get(page__key=key, locale="fr-ca")
        assert loc.status == ContentStatus.DRAFT and loc.latest_revision is not None
