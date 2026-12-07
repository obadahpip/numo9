"""Remittance advice PDF (X-02-T32): the notice sent to a supplier listing the bills a payment
settles — one per supplier per payment batch (E-06), or for one bill payment.

``remittance_context(payments)`` — the issuer, the supplier and its address, the payment date,
method and reference (cheque number, EFT file reference or the payment's reference), one row per
bill (Numo9 number, the supplier's invoice number, bill date, amount paid, early-payment discount
taken) and the total paid. ``render_remittance_advice_pdf(payments)`` prints it in the supplier's
document language (``DocumentLocaleResolver``: « Avis de paiement » for a French supplier) on
the document baseline (Letter, 1 in margins). Amounts are what was paid, never translated.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from django.utils import translation
from django.utils.translation import gettext as _

from numo9.documents.pdf import render_pdf
from numo9.i18n.documents import DocumentLocales, document_locales
from numo9.sales.pdf import _accent, _customer, _issuer
from numo9.tenancy.context import org_context

from .models import BillPayment, BillPaymentStatus

TEMPLATE = "purchases/remittance_advice.html"


def _reference(payment: BillPayment) -> str:
    batch = payment.batch
    if payment.reference:
        return payment.reference
    if batch is not None and getattr(batch, "file_creation_number", None):
        return _("EFT file %(number)s") % {"number": batch.file_creation_number}
    return ""


def remittance_context(payments: Sequence[BillPayment]) -> dict[str, Any]:
    """The advice of ``payments`` — one supplier's payments made the same day (void ones left
    out). Raises ValueError for an empty list or payments to different suppliers."""
    paid = [p for p in payments if p.status != BillPaymentStatus.VOID]
    if not paid:
        raise ValueError("no payment")
    contacts = {p.contact_id for p in paid}
    if len(contacts) != 1:
        raise ValueError("one supplier per remittance advice")
    first = paid[0]
    with org_context(first.organisation):
        rows: list[dict[str, Any]] = [
            {
                "bill": p.bill.number,
                "supplier_invoice": p.bill.supplier_invoice_no,
                "bill_date": p.bill.date,
                "amount": Decimal(p.amount),
                "discount": Decimal(p.discount or 0),
            }
            for p in sorted(paid, key=lambda x: (x.bill.date, x.bill.number))
        ]
        return {
            "accent": _accent(first.organisation),
            "issuer": _issuer(first.organisation, first.date),
            "customer": _customer(first.bill),  # the supplier's billing address
            "payment_date": first.date,
            "method": first.get_method_display(),
            "reference": _reference(first),
            "lines": rows,
            "total_paid": sum((r["amount"] for r in rows), Decimal("0")),
            "total_discount": sum((r["discount"] for r in rows), Decimal("0")),
            "currency": first.currency,
            "document_number": _reference(first),
        }


def render_remittance_advice_pdf(
    payments: Sequence[BillPayment], *, locales: DocumentLocales | None = None
) -> bytes:
    first = payments[0]
    if locales is None:
        with org_context(first.organisation):
            locales = document_locales(first.contact, first.organisation)
    with translation.override(locales.primary):
        context = remittance_context(payments)
    return render_pdf(TEMPLATE, context, locale=locales.primary)
