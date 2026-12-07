"""Invoices for the portal tests (O-05-T06): Refined Interiors Inc. (owner Dana) with a posted
invoice revised once (quantity 10 → 9: 1,130.00 → 1,017.00, "101" → "101-1"), a posted invoice
never revised, a draft, and a sales clerk."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.accounts.models import User
from numo9.sales.posting import approve
from numo9.sales.revise import revise
from numo9.sales.revisions import build_revision
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.journal_helpers import people
from tests.sales_helpers import draft, sales_books

HST = "sales.ON.standard"
DAY = dt.date(2026, 6, 15)


def invoice_books() -> dict[str, Any]:
    books = sales_books()
    org = books["org"]
    books.update(people(org))
    owner = books["owner"]
    clerk = User.objects.create_user("cal@refined.ca", name="Cal Clerk")
    OrganisationMember.objects.create(organisation=org, user=clerk, role="employee")
    books["employee"] = clerk
    revised = approve(draft(books, [("10", "100.00", HST)], due_date=DAY + dt.timedelta(30)), owner)
    with org_context(org):
        opened = build_revision(revised)
    opened.lines[0]["quantity"] = Decimal("9")
    opened.reason = "Nine hours, not ten"
    revise(revised, opened, owner)
    revised.refresh_from_db()
    plain = approve(draft(books, [("2", "50.00", HST)], due_date=DAY + dt.timedelta(30)), owner)
    books.update(revised=revised, plain=plain, draft=draft(books, [("1", "10.00", HST)]))
    return books
