"""G-07-T06 — Schedule 141 data block (engagement type, prepared by the practice, flags).

Acceptance: the fields are populated — defaults from the organisation's practice until saved,
then the saved answers; every row of the block has an answer.
"""

from __future__ import annotations

import datetime as dt

import pytest

from numo9.tax.gifi_models import Schedule141
from numo9.tax.schedule141 import block, rows, save
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .period_close_helpers import close_books

pytestmark = pytest.mark.django_db

YEAR_END = dt.date(2026, 12, 31)


def test_defaults_from_the_practice() -> None:
    books = close_books()
    data = block(books["org"], YEAR_END)
    assert data.saved is False and data.practice
    assert data.values["engagement_type"] == "compilation"
    assert data.values["prepared_by_practice"] is True
    assert data.values["accountant_name"] == data.practice
    assert data.values["professional_designation"] is True and data.values["notes_prepared"]
    assert all(answer for *_rest, answer in rows(data))


def test_without_a_practice_prepared_by_the_corporation() -> None:
    org = Organisation.objects.create(name="Solo Ltd.")
    data = block(org, YEAR_END)
    assert data.practice == "" and data.values["engagement_type"] == "none"
    assert data.values["prepared_by_practice"] is False


def test_save_and_read_back() -> None:
    books = close_books()
    org = books["org"]
    saved = save(
        org,
        YEAR_END,
        {"engagement_type": "review", "subsequent_events": True, "commitments": True},
        books["owner"],
    )
    assert saved.saved and saved.values["engagement_type"] == "review"
    assert saved.values["subsequent_events"] and saved.values["commitments"]
    assert saved.values["accountant_name"] == saved.practice  # default kept
    table = {key: answer for _part, key, _question, answer in rows(saved)}
    assert table["engagement_type"] == "Review engagement report"
    assert table["subsequent_events"] == "Yes" and table["reservation"] == "No"
    assert len(table) == 13
    again = save(org, YEAR_END, {"engagement_type": "none", "reservation": True})
    assert again.values["prepared_by_practice"] is False and again.values["reservation"] is False
    with org_context(org):
        assert Schedule141.objects.count() == 1
    assert block(org, dt.date(2025, 12, 31)).saved is False  # another year: defaults
