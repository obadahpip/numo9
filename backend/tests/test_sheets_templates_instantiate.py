"""L-03-T03 — a sheet from a template for a period ({{period_start}}, {{period_end}}, {{book}}).

Acceptance: the formulas resolve to the chosen period (the ledger values of that period and book,
computed at once). Also: date-only cells become dates, account roles and type ranges, unresolved
placeholders reported, origin recorded, names kept unique, drafts and other organisations'
templates refused, the gallery API.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.test import Client

from numo9.sheets.instantiate import instantiate
from numo9.sheets.models import CellData, SheetTemplate
from numo9.sheets.templates import new_version, publish
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.journal_helpers import people
from tests.sheet_ledger_helpers import Ledger, build_ledger

pytestmark = pytest.mark.django_db

CONTENT: dict[str, Any] = {
    "tabs": [
        {
            "name": "Rent",
            "frozen_rows": 1,
            "col_widths": {"A": 220},
            "cells": {
                "A1": "{{organisation}} — rent for {{period_start}} to {{period_end}}",
                "B1": "{{period_end}}",
                "A2": "Rent ({{book}} book)",
                "B2": {"f": '=GL("5000","{{period_start}}","{{period_end}}","{{book}}")'},
                "A3": "Amortization",
                "B3": {"f": '=GL("6400","{{period_start}}","{{period_end}}","{{book}}")'},
                "A4": "Cash at the start",
                "B4": {"f": '=GLBAL("{{account:bank}}","{{prior_period_end}}")'},
                "A5": "Expenses",
                "B5": {"f": '=GL("{{range:expense}}","{{period_start}}","{{period_end}}")'},
                "A6": "{{account:ar}}",
                "C1": {"v": 1, "c": {"text": "Check {{period_end}}"}},
            },
        },
        {"name": "Notes", "cells": {"A1": "Prepared for {{organisation}}"}},
    ]
}


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple Bakery Inc.")
    who = people(org)
    with org_context(org):
        ledger: Ledger = build_ledger(org)
    template = SheetTemplate(scope="organisation", organisation=org, name="Rent check")
    template.save()
    version = publish(new_version(template, CONTENT))
    return {"org": org, "ledger": ledger, "version": version, "template": template, **who}


def cells_of(book: Any, tab: str) -> dict[str, Any]:
    with org_context(book.organisation):
        found: dict[str, Any] = CellData.objects.get(
            worksheet__workbook=book, worksheet__name=tab
        ).cells
    return found


def make(ctx: dict[str, Any], start: dt.date, end: dt.date, book: str = "accounting") -> Any:
    with org_context(ctx["org"]):
        return instantiate(
            ctx["version"], ctx["org"], period_start=start, period_end=end, book=book
        )


def test_formulas_resolve_to_the_chosen_period(ctx: dict[str, Any]) -> None:
    march = make(ctx, dt.date(2026, 3, 1), dt.date(2026, 3, 31))
    cells = cells_of(march.workbook, "Rent")
    assert cells["B2"]["f"] == '=GL("5000","2026-03-01","2026-03-31","accounting")'
    assert cells["B2"]["v"] == 2400
    assert cells["B3"]["v"] == 0
    assert cells["B4"]["f"] == '=GLBAL("1000","2026-02-28")'
    assert cells["B4"]["v"] == 0
    assert cells["B5"]["f"] == '=GL("5000:6400","2026-03-01","2026-03-31")'
    assert cells["B5"]["v"] == 2400

    year = make(ctx, dt.date(2026, 1, 1), dt.date(2026, 12, 31), "tax")
    cells = cells_of(year.workbook, "Rent")
    assert cells["B2"]["v"] == 2400
    assert cells["B3"]["v"] == 1500  # the tax book
    assert cells["B5"]["v"] == 3715.4  # this formula names no book: accounting
    july = make(ctx, dt.date(2026, 7, 1), dt.date(2026, 7, 31))
    assert cells_of(july.workbook, "Rent")["B4"]["v"] == 8584.6  # cash at 30 June


def test_text_dates_roles_origin_and_unresolved(ctx: dict[str, Any]) -> None:
    made = make(ctx, dt.date(2026, 12, 1), dt.date(2026, 12, 31))
    book = made.workbook
    assert (book.name, book.template_origin, book.template_ref) == (
        "Rent check — 2026-12-31",
        "Rent check",
        ctx["version"].public_id,
    )
    assert (book.period_start, book.period_end) == (dt.date(2026, 12, 1), dt.date(2026, 12, 31))
    cells = cells_of(book, "Rent")
    assert cells["A1"] == "Maple Bakery Inc. — rent for 2026-12-01 to 2026-12-31"
    assert cells["B1"] == {"v": 46387.0, "z": "date"}
    assert cells["A2"] == "Rent (accounting book)"
    assert cells["A6"] == ""  # no AR account in this chart
    assert cells["C1"]["c"]["text"] == "Check 2026-12-31"
    assert made.unresolved == ["account:ar"]
    assert cells_of(book, "Notes") == {"A1": "Prepared for Maple Bakery Inc."}
    with org_context(ctx["org"]):
        tabs = list(book.live_sheets())
    assert [t.name for t in tabs] == ["Rent", "Notes"]
    assert (tabs[0].frozen_rows, tabs[0].col_widths) == (1, {"A": 220})
    again = make(ctx, dt.date(2026, 12, 1), dt.date(2026, 12, 31))
    assert again.workbook.name == "Rent check — 2026-12-31 (2)"


def test_refusals(ctx: dict[str, Any]) -> None:
    draft = new_version(ctx["template"], CONTENT)
    with org_context(ctx["org"]):
        with pytest.raises(ValidationError):
            instantiate(
                draft, ctx["org"], period_start=dt.date(2026, 1, 1), period_end=dt.date(2026, 1, 31)
            )
        with pytest.raises(ValidationError):
            instantiate(
                ctx["version"],
                ctx["org"],
                period_start=dt.date(2026, 2, 1),
                period_end=dt.date(2026, 1, 31),
            )
        with pytest.raises(ValidationError):
            instantiate(
                ctx["version"],
                ctx["org"],
                period_start=dt.date(2026, 1, 1),
                period_end=dt.date(2026, 1, 31),
                book="cash",
            )


def test_gallery_and_instantiate_api(ctx: dict[str, Any]) -> None:
    client = Client()
    client.force_login(ctx["owner"])
    base = f"/api/v1/o/{ctx['org'].public_id}/sheets/templates"
    listed = client.get(base).json()
    mine = next(t for t in listed["results"] if t["name"] == "Rent check")
    assert mine["scope"] == "organisation" and mine["tabs"] == ["Rent", "Notes"]
    assert mine["preview"][1][1].startswith("=GL(")
    created = client.post(
        f"{base}/{mine['version']['id']}/instantiate",
        {"period_start": "2026-03-01", "period_end": "2026-03-31", "book": "tax"},
        content_type="application/json",
    )
    assert created.status_code == 201, created.content
    body = created.json()
    assert body["template_origin"] == "Rent check" and body["unresolved"] == ["account:ar"]
    tab = body["tabs"][0]["id"]
    cells = client.get(f"/api/v1/o/{ctx['org'].public_id}/sheets/{body['id']}/tabs/{tab}").json()
    assert cells["values"]["B2"] == 2400
    # another organisation's template version is a 404
    other = Organisation.objects.create(name="Birch Garage")
    theirs = SheetTemplate(scope="organisation", organisation=other, name="Theirs")
    theirs.save()
    version = publish(new_version(theirs, CONTENT))
    refused = client.post(
        f"{base}/{version.public_id}/instantiate",
        {"period_start": "2026-03-01", "period_end": "2026-03-31"},
        content_type="application/json",
    )
    assert refused.status_code == 404
