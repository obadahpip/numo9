"""A historical receivables fixture for the K-03 aging tests (open items as at a date).

Ontario customer ON; customer BC; dates in 2026:

- **INV A** — 113.00 (100 + HST), dated 1 May, due 31 May; paid 50.00 on 20 June and 63.00 on
  10 July (the second payment is after the 30 June as-at date);
- **INV B** — 1,130.00 dated 1 June, due 1 July, **revised** to 1,017.00 (current revision 101-1);
- **INV C** — 224.00 (200 + GST + PST) dated 15 March, due 14 April (BC customer): unpaid — 77
  days past due on 30 June;
- **INV D** — 339.00 dated 15 July (after the as-at date);
- a **prepayment** of 40.00 from ON on 25 June (no invoice to pay);
- a **credit note** CN of 56.50 for ON dated 28 June, 20.00 of it applied to INV B on 5 July.

As at 30 June: A 63.00 (1–30), B 1,017.00 (current), C 224.00 (61–90), prepayment −40.00 and
the credit note −56.50 (current, no due date) — total 1,207.50.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.banking.services import create_bank_account
from numo9.sales.credit_notes import approve as approve_note
from numo9.sales.credit_notes import recalculate as recalculate_note
from numo9.sales.models import CreditApplication, CreditNote, CreditNoteLine
from numo9.sales.posting import approve
from numo9.sales.receipts import receive_payment
from numo9.sales.revise import revise
from numo9.sales.revisions import build_revision
from numo9.tax.resolver import code_for
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.sales_helpers import draft, sales_books

D = Decimal
AS_AT = dt.date(2026, 6, 30)
HST = "sales.ON.standard"


def _invoice(books: dict[str, Any], price: str, day: dt.date, due: dt.date, **kw: Any) -> Any:
    made = draft(books, [("1", price, kw.pop("tax", HST))], date=day, **kw)
    with org_context(books["org"]):
        made.due_date = due
        made.save(update_fields=["due_date"])
    return approve(made, books["owner"])


def historical_books() -> dict[str, Any]:
    books = sales_books()
    books.update(people(books["org"]))
    org = books["org"]
    books["bank"] = create_bank_account(org, type="chequing", display_name="TD Chequing")
    on, bc = books["customers"]["ON"], books["customers"]["BC"]
    a = _invoice(books, "100.00", dt.date(2026, 5, 1), dt.date(2026, 5, 31))
    b = _invoice(books, "1000.00", dt.date(2026, 6, 1), dt.date(2026, 7, 1))
    c = _invoice(
        books,
        "200.00",
        dt.date(2026, 3, 15),
        dt.date(2026, 4, 14),
        province="BC",
        tax="sales.BC.standard",
    )
    d = _invoice(books, "300.00", dt.date(2026, 7, 15), dt.date(2026, 8, 14))
    with org_context(org):
        opened = build_revision(b)
    opened.lines[0]["unit_price"] = D("900.00")
    opened.reason = "Discount agreed"
    revise(b, opened, books["owner"])
    receive_payment(
        on, books["bank"], dt.date(2026, 6, 20), D("50.00"), allocations=[(a, D("50.00"))]
    )
    receive_payment(
        on, books["bank"], dt.date(2026, 7, 10), D("63.00"), allocations=[(a, D("63.00"))]
    )
    receive_payment(on, books["bank"], dt.date(2026, 6, 25), D("40.00"), allocations=[])
    with org_context(org):
        note = CreditNote(organisation=org, contact=on, date=dt.date(2026, 6, 28))
        note.save()
        CreditNoteLine(
            organisation=org,
            document=note,
            description="Returned",
            quantity=D("1"),
            unit_price=D("50.00"),
            account=books["revenue"],
            tax_code=code_for(HST, "sales", note.date, org),
        ).save()
        recalculate_note(note)
    note = approve_note(note, books["owner"])
    with org_context(org):
        b.refresh_from_db()
        CreditApplication(
            organisation=org,
            credit_note=note,
            invoice=b,
            amount=D("20.00"),
            date=dt.date(2026, 7, 5),
        ).save()
        for made in (a, b, c, d):
            made.refresh_from_db()
    books.update({"a": a, "b": b, "c": c, "d": d, "note": note, "on": on, "bc": bc})
    return books
