"""The D-09 fixture: an Ontario organisation (Toronto time) with invoices in every list tab.

Frozen at ``NOW`` — 03:30 UTC on 1 Oct is 23:30 on 30 Sep in Toronto, so the organisation's
"today" (``TODAY``) is still 30 Sep. All amounts are HST-inclusive (13 %):

=========  ==================  =========  ==================  ============  ==========
invoice    status              customer   due                 total         amount due
=========  ==================  =========  ==================  ============  ==========
draft A    draft               ON         —                   113.00        —
draft B    draft               ON         —                   226.00        —
waiting    awaiting approval   ON         —                   565.00        —
P1         approved            ON         today               1,130.00      1,130.00
P2         approved            ON         today − 1           452.00        452.00
P3         partially paid      ON         today − 45          2,825.00      2,000.00
P4         approved            ON2        today − 120         339.00        226.00 (CN 113 applied)
P5 (101-1) approved, revised   ON2        today + 10          1,017.00      1,017.00
paid       paid                ON         today − 200         113.00        0
voided     void                ON         today − 60          226.00        0
deleted    draft, deleted      ON         —                   5,650.00      —
=========  ==================  =========  ==================  ============  ==========

Credit notes: CN applied to P4 (113.00) and a draft (56.50).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.banking.services import create_bank_account
from numo9.contacts.models import Address, AddressKind
from numo9.sales.credit_notes import apply_credit_note
from numo9.sales.models import Invoice, InvoiceStatus
from numo9.sales.posting import approve, void
from numo9.sales.receipts import receive_payment
from numo9.sales.revise import revise
from numo9.sales.revisions import build_revision
from numo9.tenancy.context import org_context
from tests.contact_helpers import contact
from tests.credit_note_helpers import credit_note, posted_credit_note
from tests.journal_helpers import people
from tests.sales_helpers import draft, sales_books

NOW = "2026-10-01T03:30:00Z"
TODAY = dt.date(2026, 9, 30)
D = Decimal
HST = "sales.ON.standard"

EXPECTED_TABS = {
    "all": (9, "6780.00"),  # no void, no deleted
    "draft": (2, "339.00"),
    "awaiting_approval": (1, "565.00"),
    "awaiting_payment": (5, "4825.00"),
    "overdue": (3, "2678.00"),
    "paid": (1, "113.00"),
    "credit_notes": (2, "169.50"),
    "void": (1, "226.00"),
    "revised": (1, "1017.00"),  # p5, revised to 101-1 (Y-02-T12)
}


def sales_list_books() -> dict[str, Any]:
    books = sales_books()
    org = books["org"]
    org.time_zone = "America/Toronto"
    org.save(update_fields=["time_zone"])
    books.update(people(org))
    owner = books["owner"]
    with org_context(org):
        second = contact(org, "Second Ontario Ltd", roles=["customer"])
        Address(
            organisation=org,
            contact=second,
            kind=AddressKind.BILLING,
            country="CA",
            province="ON",
            city="Ottawa",
        ).save()
        books["customers"]["ON2"] = second

    def posted(quantity: str, due: dt.date, province: str = "ON") -> Invoice:
        made = draft(
            books,
            [(quantity, "100.00", HST)],
            province=province,
            date=due - dt.timedelta(days=30),
            due_date=due,
        )
        return approve(made, owner)

    found: dict[str, Any] = {}
    found["draft_a"] = draft(books, [("1", "100.00", HST)])
    found["draft_b"] = draft(books, [("2", "100.00", HST)])
    waiting = draft(books, [("5", "100.00", HST)])
    with org_context(org):
        Invoice._base_manager.filter(pk=waiting.pk).update(status=InvoiceStatus.AWAITING_APPROVAL)
    found["waiting"] = waiting
    found["p1"] = posted("10", TODAY)
    found["p2"] = posted("4", TODAY - dt.timedelta(days=1))
    found["p3"] = posted("25", TODAY - dt.timedelta(days=45))
    found["p4"] = posted("3", TODAY - dt.timedelta(days=120), province="ON2")
    p5 = posted("10", TODAY + dt.timedelta(days=10), province="ON2")
    with org_context(org):
        opened = build_revision(p5)
    opened.lines[0]["quantity"] = D("9")
    opened.reason = "Nine hours, not ten"
    revise(p5, opened, owner)
    found["p5"] = p5
    paid = posted("1", TODAY - dt.timedelta(days=200))
    voided = posted("2", TODAY - dt.timedelta(days=60))
    void(voided, owner)
    found["voided"] = voided
    deleted = draft(books, [("50", "100.00", HST)])
    with org_context(org):
        deleted.soft_delete()
    bank = create_bank_account(org, type="chequing", display_name="TD Chequing")
    books["bank"] = bank
    receive_payment(
        found["p3"].contact,
        bank,
        TODAY - dt.timedelta(days=10),
        D("825.00"),
        owner,
        allocations=[(found["p3"], D("825.00"))],
    )
    receive_payment(
        paid.contact,
        bank,
        TODAY - dt.timedelta(days=150),
        D("113.00"),
        owner,
        allocations=[(paid, D("113.00"))],
    )
    found["paid"] = paid
    note = posted_credit_note(
        books, "100.00", owner, contact=second, date=TODAY - dt.timedelta(days=5)
    )
    apply_credit_note(note, [(found["p4"], D("113.00"))], owner, date=TODAY - dt.timedelta(days=5))
    found["note"] = note
    found["note_draft"] = credit_note(books, [("1", "50.00", HST)], contact=second)
    with org_context(org):
        for key in ("p1", "p2", "p3", "p4", "p5", "paid", "voided"):
            found[key].refresh_from_db()
    books["invoices"] = found
    return books
