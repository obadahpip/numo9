"""E-07-T09 — the invoice PDF's early-payment discount line: an invoice on 2/10 net 30 says
"Pay $1,107.40 by … to save $22.60." under the totals and gives the discounted amount in the
payment advice while the window is open (text snapshot); after the window, or without terms,
no line."""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
from typing import Any

import pytest

from numo9.contacts.models import PaymentTerm
from numo9.sales.pdf import invoice_context, render_invoice_pdf
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.sales_helpers import DAY, draft
from tests.test_invoice_pdf import books, normalised, squeezed, text_of

pytestmark = pytest.mark.django_db
SNAPSHOT = Path(__file__).parent / "snapshots" / "invoice_discount_pdf.txt"
__all__ = ["books"]


def on_terms(books: dict[str, Any]) -> Any:
    with org_context(books["org"]):
        term = PaymentTerm.objects.get(code="2_10_net_30")
    return approve(
        draft(books, [("1", "1000.00", "sales.ON.standard")], terms=term), books["owner"]
    )


def test_pdf_shows_pay_by_to_save(books: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("django.utils.timezone.localdate", lambda *a, **k: DAY)
    invoice = on_terms(books)
    text = normalised(text_of(render_invoice_pdf(invoice)))
    flat = squeezed(text)
    assert "Pay$1,107.40by25Jun2026tosave$22.60." in flat
    assert "Paidby25Jun2026$1,107.40" in flat  # the payment advice
    if os.environ.get("NUMO9_UPDATE_SNAPSHOTS") or not SNAPSHOT.exists():
        SNAPSHOT.write_text(text + "\n", encoding="utf-8")
    assert squeezed(text) == squeezed(SNAPSHOT.read_text(encoding="utf-8"))


def test_no_line_after_the_window_or_without_terms(
    books: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    invoice = on_terms(books)
    monkeypatch.setattr(
        "django.utils.timezone.localdate", lambda *a, **k: DAY + dt.timedelta(days=11)
    )
    assert invoice_context(invoice)["early_discount"] is None
    plain = approve(draft(books, [("1", "50.00", "sales.ON.standard")]), books["owner"])
    assert invoice_context(plain)["early_discount"] is None
