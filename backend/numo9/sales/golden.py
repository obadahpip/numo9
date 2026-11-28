"""The golden revision scenario (D-03b-T24) — the D-03b acceptance, and the exit demo:

    scenario = build_revision_golden(organisation, user, customer)

1. invoice **101** to an Ontario customer: 10 h × 100.00 + HST 13 % = **1,130.00**, approved
   (posted: Dr AR 1,130.00 / Cr revenue 1,000.00 / Cr GST/HST payable 130.00);
2. revised to 9 h ("Price correction: 9 hours, not 10") → **101-1** at **1,017.00**: the first
   journal reversed and a new one posted in one transaction, both linked to the revision; AR for
   the customer changes by exactly −113.00, GST/HST payable by −13.00; the tax report for the
   period reflects 1,017.00 only; 101 stays viewable, superseded.

The invoice numbering starts at 101 ("101", no prefix) when the organisation has issued no
invoice yet, so the demo shows the plan's numbers; otherwise the next number is used. The
amounts come from the books' own tax code (``sales.ON.standard``) — nothing is hard-coded but
the quantities and the price. Command: ``manage.py seed_revision_scenario <org public id>``.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from numo9.tenancy.context import org_context

from .models import Invoice, InvoiceLine, InvoiceRevision

HOURS, REVISED_HOURS, RATE = Decimal("10"), Decimal("9"), Decimal("100.00")
TAX_CODE = "sales.ON.standard"
REASON = "Price correction: 9 hours, not 10"
FIRST_NUMBER = 101


@dataclass(frozen=True)
class GoldenScenario:
    invoice: Invoice
    original: InvoiceRevision
    revision: InvoiceRevision


def _number_from_101(organisation: Any) -> None:
    from numo9.orgsettings.models import DocType, NumberingSequence

    sequence = NumberingSequence._base_manager.filter(
        organisation=organisation, doc_type=DocType.INVOICE, deleted_at__isnull=True
    ).first()
    if sequence is None:
        sequence = NumberingSequence(organisation=organisation, doc_type=DocType.INVOICE)
    elif sequence.next_number != 1:
        return  # numbers were issued: keep the sequence gap-free
    sequence.prefix, sequence.padding, sequence.next_number = "", 3, FIRST_NUMBER
    sequence.save()


def build_revision_golden(
    organisation: Any, user: Any, customer: Any, date: dt.date | None = None
) -> GoldenScenario:
    """Invoice 101 at 1,130.00, revised to 101-1 at 1,017.00 (module docstring)."""
    from django.utils import timezone

    from numo9.ledger.models import Account
    from numo9.tax.resolver import code_for

    from .posting import approve, recalculate
    from .revise import revise
    from .revisions import build_revision

    with org_context(organisation):
        _number_from_101(organisation)
        revenue = Account.objects.filter(subtype="revenue").order_by("code").first()
        day = date or timezone.localdate()
        invoice = Invoice(
            organisation=organisation, contact=customer, date=day, reference="GOLDEN-101"
        )
        invoice.save()
        InvoiceLine(
            organisation=organisation,
            document=invoice,
            position=0,
            description="Design consultation (hours)",
            quantity=HOURS,
            unit_price=RATE,
            account=revenue,
            tax_code=code_for(TAX_CODE, "sales", day, organisation),
        ).save()
        recalculate(invoice)
    approved = approve(invoice, user)
    with org_context(organisation):
        approved.refresh_from_db()
        opened = build_revision(approved)
    opened.lines[0]["quantity"] = REVISED_HOURS
    opened.reason = REASON
    revision = revise(approved, opened, user)
    with org_context(organisation):
        approved.refresh_from_db()
        original = InvoiceRevision.objects.get(invoice=approved, revision=0)
    return GoldenScenario(invoice=approved, original=original, revision=revision)
