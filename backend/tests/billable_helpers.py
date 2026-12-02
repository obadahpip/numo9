"""Shared helpers for the J-03 tests (time & expense to invoice): an Ontario organisation with
the template chart (``sales_books``), its people, a project for the Ontario customer, approved
billable time and draft invoices."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.projects.models import Project
from numo9.sales.models import Invoice
from numo9.tenancy.context import org_context
from numo9.timesheets.models import TimeEntry, TimeEntryStatus
from tests.project_helpers import project, task
from tests.sales_helpers import draft, sales_books
from tests.timesheet_helpers import member

MONDAY = dt.date(2026, 11, 23)


def billing_books(name: str = "Refined Interiors Inc.") -> dict[str, Any]:
    """``sales_books`` + Dana (owner), Alex and Jo (employees), project RENO-24 for the Ontario
    customer at 100.00 an hour with tasks Demolition and Cabinets (120.00 an hour), and FIT-07
    for the British Columbia customer."""
    books = sales_books(name)
    org = books["org"]
    books["owner"] = member(org, "dana@refined.ca", "Dana Lee", "owner")
    books["alex"] = member(org, "alex@refined.ca", "Alex Morin")
    books["jo"] = member(org, "jo@refined.ca", "Jo Tremblay")
    books["reno"] = project(
        org,
        "RENO-24",
        "Kitchen renovation",
        contact=books["customers"]["ON"],
        hourly_rate=Decimal("100"),
    )
    books["demolition"] = task(books["reno"], "Demolition")
    books["cabinets"] = task(books["reno"], "Cabinets", rate=Decimal("120"))
    books["fit"] = project(org, "FIT-07", "Store fit-out", contact=books["customers"]["BC"])
    return books


def approved_time(
    person: Any,
    target: Project,
    minutes: int = 60,
    day: dt.date = MONDAY,
    *,
    billable: bool = True,
    **fields: Any,
) -> TimeEntry:
    """An approved entry at its resolved rate (the J-02 rules run; the status is set directly —
    the workflow is exercised by the functional test)."""
    from numo9.timesheets.rates import apply_rates

    with org_context(target.organisation):
        made = TimeEntry(
            organisation=target.organisation,
            user=person,
            project=target,
            date=day,
            minutes=minutes,
            billable=billable,
            **fields,
        )
        apply_rates(made)
        made.save()
        made.status = TimeEntryStatus.APPROVED
        made.save(update_fields=["status", "updated_at"])
        return made


def draft_invoice(books: dict[str, Any], province: str = "ON", **fields: Any) -> Invoice:
    """A draft invoice with one typed line of 50.00 for the province's customer."""
    return draft(books, [("1", "50.00", "sales.ON.standard")], province=province, **fields)
