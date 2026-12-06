"""O-02-T04 — ``EngagementLetterTemplate``: practice-level, versioned, English / French bodies with
placeholders, and Numo9's default (original) template seeded on first use.

Acceptance: the template renders with the organisation's and the services' placeholders.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.core.exceptions import ValidationError

from numo9.practice import catalogue
from numo9.practice.engagements import LineInput, create_engagement
from numo9.practice.letters import current_template, render_letter_text, render_text, save_template
from numo9.practice.models import EngagementLetterTemplate
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db


@pytest.fixture
def w(monkeypatch: pytest.MonkeyPatch) -> EngagementWorld:
    monkeypatch.setattr(catalogue, "today", lambda: dt.date(2026, 12, 6))
    return EngagementWorld()


def test_default_template_renders_organisation_and_services(w: EngagementWorld) -> None:
    template = current_template(w.firm)
    assert (template.version, template.name) == (1, "Engagement letter")
    assert current_template(w.firm).pk == template.pk  # seeded once
    engagement = create_engagement(
        w.firm,
        w.maple,
        user=w.sam,
        lines=[LineInput(w.year_end), LineInput(w.bookkeeping, quantity=12)],
        period_start=dt.date(2026, 1, 1),
        period_end=dt.date(2026, 12, 31),
        owner_staff=w.sam_member,
    )
    english = render_letter_text(engagement, template, "en-ca")
    assert "Engagement letter ENG-0001" in english
    assert (
        "This letter confirms the services Lakeview CPA will provide to Maple & Pine Supply Co."
        in english
    )
    assert "- T2 year-end package — 1 × $1,850.00" in english
    assert "- Monthly bookkeeping — 12 × $350.00" in english
    assert "Period covered: 2026-01-01 – 2026-12-31" in english
    assert "Fees: $6,050.00 plus applicable taxes" in english
    assert english.rstrip().endswith("Sam Patel\nLakeview CPA")
    assert "{" not in english
    french = render_letter_text(engagement, template, "fr-ca")
    assert "Lettre de mission ENG-0001" in french
    assert "6 050,00 $ plus les taxes applicables" in french
    assert "- T2 year-end package — 1 × 1\u202f850,00 $" in french  # the service as sold


def test_a_change_is_a_new_version_and_fields_are_checked(w: EngagementWorld) -> None:
    current_template(w.firm)
    second = save_template(
        w.firm, "Year-end letter", "Hello {organisation}", "Bonjour {organisation}"
    )
    assert second.version == 2 and current_template(w.firm) == second
    assert EngagementLetterTemplate.objects.for_practice(w.firm).count() == 2
    with pytest.raises(ValidationError) as refused:
        save_template(w.firm, "Bad", "Hi {client_name}", "Salut")
    assert refused.value.code == "practice.letter.unknown_field"
    assert (
        render_text("Hi {organisation} {unknown}", {"organisation": "Maple"})
        == "Hi Maple {unknown}"
    )
