"""Credit notes for the D-06 tests: a draft credit note on the D-03a sales books (``sales_books``)
and an approved one."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.sales.credit_notes import approve, recalculate
from numo9.sales.models import CreditNote, CreditNoteLine
from numo9.tax.resolver import code_for
from numo9.tenancy.context import org_context
from tests.sales_helpers import DAY

__all__ = ["credit_note", "posted_credit_note"]


def credit_note(
    books: dict[str, Any],
    lines: list[tuple[str, str, str]],
    *,
    contact: Any = None,
    date: dt.date = DAY,
    **fields: Any,
) -> CreditNote:
    """A draft credit note: ``lines`` = (quantity, unit price, tax code key)."""
    org = books["org"]
    with org_context(org):
        note = CreditNote(
            organisation=org,
            contact=contact or books["customers"]["ON"],
            date=date,
            **fields,
        )
        note.save()
        for position, (quantity, price, key) in enumerate(lines):
            CreditNoteLine(
                organisation=org,
                document=note,
                position=position,
                description=f"Line {position + 1}",
                quantity=Decimal(quantity),
                unit_price=Decimal(price),
                account=books["revenue"],
                tax_code=code_for(key, "sales", date, org) if key else None,
            ).save()
        return recalculate(note)


def posted_credit_note(books: dict[str, Any], price: str, user: Any, **fields: Any) -> CreditNote:
    """An approved credit note of ``price`` + HST (Ontario)."""
    return approve(credit_note(books, [("1", price, "sales.ON.standard")], **fields), user)
