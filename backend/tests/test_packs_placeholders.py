"""K-06-T05 — the placeholder renderer (safe templating).

Acceptance: an unknown placeholder is flagged. Also: known placeholders replaced as plain text
(values never interpreted — braces, HTML or template syntax in a value print as written),
missing values flagged, broken braces flagged with their line, headings / paragraphs / signature
blocks, publishing refused for an unknown placeholder or an empty text, the values of a pack run
(legal name, long dates in English and French, the serving practice, the section options), and the
engagement report section rendering the seeded Numo9 wording or the practice's version.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from numo9.packs.placeholders import (
    PLACEHOLDERS,
    TemplateInvalid,
    assert_publishable,
    long_date,
    render,
    scan,
    values_for,
)
from numo9.packs.sections import SectionContext, registry
from numo9.packs.template_models import EngagementTemplate
from numo9.packs.templates import new_draft, publish
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, Practice, PracticeAssignment
from tests.pack_helpers import YEAR, set_legal_name

pytestmark = pytest.mark.django_db

VALUES = {
    "legal_name": "Refined Interiors Inc.",
    "period_start": "1 January 2026",
    "period_end": "31 December 2026",
    "practice_name": "North Star CPA",
    "signing_accountant": "Sam Patel, CPA",
    "report_date": "15 February 2027",
    "framework": "ASPE",
}


def test_unknown_placeholder_flagged() -> None:
    text = "To {{ legal_name }}\n\nOffice in {{ client_city }} and {{legal_name}}."
    found = scan(text)
    assert found.used == ("legal_name",)
    assert [(u.name, u.line) for u in found.unknown] == [("client_city", 3)]
    out = render(text, VALUES)
    assert [u.as_dict() for u in out.unknown] == [{"name": "client_city", "line": 3}]
    assert out.blocks[1]["text"] == "Office in {{ client_city }} and Refined Interiors Inc.."
    with pytest.raises(TemplateInvalid) as raised:
        assert_publishable(text)
    assert [e.code for e in raised.value.error_list] == ["packs.template.unknown_placeholder"]
    assert "client_city" in raised.value.messages[0] and "line 3" in raised.value.messages[0]


def test_broken_braces_and_expressions_are_unknown() -> None:
    text = "A {{ legal_name\n\nB {{ legal_name|upper }} C {{ settings.SECRET_KEY }} D {{ }}"
    names = [(u.name, u.line) for u in scan(text).unknown]
    assert names == [
        ("{{ … }}", 1),
        ("legal_name|upper", 3),
        ("settings.SECRET_KEY", 3),
        ("{{ }}", 3),
    ]
    with pytest.raises(TemplateInvalid):
        assert_publishable(text)
    with pytest.raises(TemplateInvalid) as empty:
        assert_publishable("  \n ")
    assert empty.value.code == "packs.template.empty"
    assert_publishable("## Title\n\n" + " ".join(f"{{{{ {name} }}}}" for name in PLACEHOLDERS))


def test_values_are_plain_text_never_interpreted() -> None:
    hostile = {**VALUES, "legal_name": "<b>{{ framework }}</b> {% now 'Y' %}"}
    out = render("To {{ legal_name }}.", hostile)
    assert out.blocks == [{"type": "paragraph", "text": "To <b>{{ framework }}</b> {% now 'Y' %}."}]


def test_blocks_and_missing_values() -> None:
    text = "## Report\n\nWe did\nthe work.\n\n{{ practice_name }}\n{{ signing_accountant }}"
    out = render(text, {**VALUES, "signing_accountant": ""})
    assert out.blocks == [
        {"type": "heading", "text": "Report"},
        {"type": "paragraph", "text": "We did the work."},
        {"type": "signature", "text": "North Star CPA\n"},
    ]
    assert out.missing == ["signing_accountant"] and out.unknown == []


def test_long_dates() -> None:
    assert long_date(dt.date(2026, 12, 31)) == "31 December 2026"
    assert long_date(dt.date(2026, 1, 1), "fr-ca") == "1er janvier 2026"
    assert long_date(dt.date(2026, 8, 15), "fr-CA") == "15 août 2026"


@pytest.fixture
def org() -> Organisation:
    org = Organisation.objects.create(name="Refined")
    set_legal_name(org)
    practice = Practice.objects.create(name="North Star CPA")
    PracticeAssignment.objects.create(practice=practice, organisation=org)
    return org


def test_values_for_a_run(org: Organisation) -> None:
    with org_context(org):
        values = values_for(
            org,
            YEAR,
            {"signing_accountant": "Sam Patel, CPA", "report_date": "2027-02-15", "framework": ""},
        )
    assert values == {
        "legal_name": "Refined Interiors Inc.",
        "period_start": "1 January 2026",
        "period_end": "31 December 2026",
        "practice_name": "North Star CPA",
        "signing_accountant": "Sam Patel, CPA",
        "report_date": "15 February 2027",
        "framework": "Canadian accounting standards for private enterprises",
    }


def test_engagement_section_renders_numo9_wording_then_the_practice_version(
    org: Organisation,
) -> None:
    section = registry.get("engagement_report")
    options = section.clean_options(
        {"type": "compilation", "signing_accountant": "Sam Patel, CPA", "report_date": "2027-02-15"}
    )
    with org_context(org):
        content: Any = section.render(SectionContext(org, YEAR, options)).as_dict()
    assert content["kind"] == "letter"
    assert content["body"]["template"]["scope"] == "numo9"
    assert content["body"]["template"]["review_status"] == "pending_client_review"
    texts = [b["text"] for b in content["body"]["blocks"]]
    assert texts[0] == "Compilation engagement report"
    assert "To the management of Refined Interiors Inc." in texts
    assert any("1 January 2026 to 31 December 2026" in t for t in texts)
    assert texts[-1] == "North Star CPA\nSam Patel, CPA\n15 February 2027"
    assert content["body"]["unknown"] == [] and content["body"]["missing"] == []

    base = EngagementTemplate.objects.get(
        scope="numo9", type="compilation", version=1, language="en-ca"
    )
    practice = Practice.objects.get(name="North Star CPA")
    ours = new_draft(base, practice)
    ours.body = (
        "## Our report\n\nPrepared for {{ legal_name }}\n\n{{ practice_name }}\n{{ report_date }}"
    )
    ours.save()
    publish(ours)
    with org_context(org):
        content = section.render(SectionContext(org, YEAR, options)).as_dict()
    assert content["body"]["template"]["scope"] == "practice"
    assert [b["text"] for b in content["body"]["blocks"]][:2] == [
        "Our report",
        "Prepared for Refined Interiors Inc.",
    ]


def test_publishing_refuses_an_unknown_placeholder(org: Organisation) -> None:
    base = EngagementTemplate.objects.get(scope="numo9", type="review", version=1, language="en-ca")
    draft = new_draft(base, Practice.objects.get(name="North Star CPA"))
    draft.body += "\n\n{{ partner_licence }}"
    draft.save()
    with pytest.raises(TemplateInvalid):
        publish(draft)
    draft.refresh_from_db()
    assert draft.status == "draft"
