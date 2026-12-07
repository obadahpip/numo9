"""Q-04-T08 — search titles / descriptions from the CMS with length checks; missing meta flagged
in the CMS (page list, language editor, blog list)."""

from __future__ import annotations

import uuid

import pytest
from django.urls import reverse

from numo9.website_cms import seo
from numo9.website_cms.models import BlogPost
from tests.cms_helpers import editor_client, page_with_revision

pytestmark = pytest.mark.django_db

GOOD_TITLE = "Payroll for Canadian businesses"  # 31 + " · Numo9" = 39
GOOD_DESCRIPTION = (
    "Run payroll with CPP, EI and income tax worked out for every province, "
    "pay stubs by email and remittances on time."
)  # 116


def codes(findings: list[seo.Finding]) -> list[str]:
    return [f.code for f in findings]


def test_good_snippet_has_no_finding() -> None:
    assert seo.snippet_findings("Payroll", GOOD_TITLE, GOOD_DESCRIPTION) == []


def test_missing_meta_is_flagged() -> None:
    found = seo.snippet_findings("Payroll", "", "")
    assert codes(found) == ["seo.title_missing", "seo.title_short", "seo.description_missing"]
    assert found[0].message == "No search title: search engines show the page title."


@pytest.mark.parametrize(
    ("meta_title", "meta_description", "expected"),
    [
        ("x" * 52, GOOD_DESCRIPTION, []),  # 52 + 8 = 60: fits
        ("x" * 53, GOOD_DESCRIPTION, ["seo.title_long"]),
        ("x" * 14, GOOD_DESCRIPTION, ["seo.title_short"]),
        (GOOD_TITLE, "y" * 160, []),
        (GOOD_TITLE, "y" * 161, ["seo.description_long"]),
        (GOOD_TITLE, "y" * 49, ["seo.description_short"]),
        (GOOD_TITLE, "y" * 50, []),
    ],
)
def test_length_limits(meta_title: str, meta_description: str, expected: list[str]) -> None:
    assert codes(seo.snippet_findings("Page", meta_title, meta_description)) == expected


def test_messages_carry_lengths() -> None:
    [long] = seo.snippet_findings("P", "x" * 70, GOOD_DESCRIPTION)
    assert long.message.startswith("Search title too long: 78 characters")
    assert seo.summary([]) == "✓" and seo.summary([long]) == "⚠ 1"


def test_page_list_and_editor_flag_missing_meta() -> None:
    complete = page_with_revision(
        key="pricing", slug="pricing", meta_title=GOOD_TITLE, meta_description=GOOD_DESCRIPTION
    )
    bare = page_with_revision(key="about", slug="about", title="About")
    browser = editor_client()
    listing = browser.get(reverse("admin:website_cms_page_changelist")).content.decode()
    assert "EN ✓" in listing and "EN ⚠ 3" in listing
    url = reverse("admin:website_cms_page_locale", args=[bare.page_locale.page_id, "en-ca"])
    editor = browser.get(url).content.decode()
    assert 'data-testid="seo-findings"' in editor
    assert 'data-code="seo.description_missing"' in editor
    assert "You can still save and publish." in editor
    url = reverse("admin:website_cms_page_locale", args=[complete.page_locale.page_id, "en-ca"])
    assert 'data-testid="seo-findings"' not in browser.get(url).content.decode()


def test_blog_list_flags_description() -> None:
    BlogPost.objects.create(
        translation_key=uuid.uuid4(),
        locale="en-ca",
        slug="gst-basics",
        title="GST basics for owners",
        body="<p>x</p>",
    )
    listing = editor_client().get(reverse("admin:website_cms_blogpost_changelist"))
    assert "⚠ 1 — No search description" in listing.content.decode()
