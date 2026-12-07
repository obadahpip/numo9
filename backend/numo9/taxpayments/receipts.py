"""Tax-payment receipts (G-09-T24) — a PDF per confirmed payment, stored once in Documents.

``receipt_context(payment, locale)`` — what the receipt prints, every label a translation key
(EN / FR): the organisation, the obligation (type, agency), the period, the program account, the
due date, the amount, the route, the payment date, the confirmation number, the journal number
(JE ref) and the source bank account (its name only — never the account number).

``receipt_pdf(payment, locale)`` — ``taxpayments/receipt.html`` on the A-10 WeasyPrint pipeline
(``documents/base.html``: Letter 8.5 × 11 in, 1 in margins), in the organisation's language.

``issue_receipt(payment)`` — under a row lock on the payment: a confirmed payment without a
receipt gets its PDF stored with the organisation's documents (A-06 ``store_received``), **tagged
with the tax period** — ``period`` = the period end's ``YYYY-MM`` and ``tax_year`` its year (the
documents filters), tags ``tax-payment-receipt``, the obligation type and ``<start>/<end>`` — and
linked as ``TaxPayment.receipt``. A payment that already has its receipt is returned unchanged:
**the receipt is stored once** (a replayed confirmation, a re-run job). Not confirmed → refused
(``taxpayments.receipt.not_confirmed``).

``queue_receipt(payment)`` — the ``status_updates.AFTER_CONFIRMED`` hook (after posting, so the
receipt shows the journal): starts the ``numo9.taxpayments.receipt`` job (A-08) keyed by the
payment, so the PDF and the object storage are never inside the confirmation's transaction and a
second confirmation never queues a second receipt.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import translation
from django.utils.translation import gettext as _

from numo9.documents.formatting import format_date, format_money
from numo9.tenancy.context import org_context

from .models import PaymentStatus, TaxPayment, TaxPaymentError

TEMPLATE = "taxpayments/receipt.html"
RECEIPT_TAG = "tax-payment-receipt"
JOB = "numo9.taxpayments.receipt"


def receipt_locale(payment: TaxPayment) -> str:
    return "fr-ca" if str(payment.organisation.locale).lower().startswith("fr") else "en-ca"


def period_text(payment: TaxPayment, locale: str) -> str:
    obligation = payment.obligation
    if obligation.period_start and obligation.period_end:
        if obligation.period_start == obligation.period_end:
            return format_date(obligation.period_end, locale)
        start = format_date(obligation.period_start, locale)
        return f"{start} – {format_date(obligation.period_end, locale)}"
    return "—"


def receipt_context(payment: TaxPayment, locale: str) -> dict[str, Any]:
    obligation = payment.obligation
    with translation.override(locale):
        journal = payment.journal
        bank = payment.source_account
        rows = [
            (_("Obligation"), obligation.label),
            (_("Type"), str(obligation.get_kind_display())),
            (_("Paid to"), str(obligation.get_agency_display())),
            (_("Period"), period_text(payment, locale)),
            (_("Program account"), obligation.program_account or "—"),
            (_("Due date"), format_date(obligation.due_date, locale)),
            (_("Amount paid"), format_money(payment.amount, locale)),
            (_("Route"), str(payment.get_route_display())),
            (
                _("Payment date"),
                format_date(payment.payment_date, locale) if payment.payment_date else "—",
            ),
            (_("Confirmation number"), payment.confirmation_no or "—"),
            (
                _("Journal entry"),
                str(journal.number) if journal is not None and journal.number else "—",
            ),
            (_("Paid from"), bank.display_name if bank is not None else "—"),
        ]
        return {
            "issuer": {"legal_name": payment.organisation.name},
            "title": _("Tax payment receipt"),
            "rows": rows,
            "reference": str(payment.public_id),
            "disclaimer": _(
                "Numo9 recorded this payment and its confirmation. The agency's own statement of "
                "account is the official record of what it received."
            ),
        }


def receipt_pdf(payment: TaxPayment, locale: str | None = None) -> bytes:
    from numo9.documents.pdf import render_pdf

    language = locale or receipt_locale(payment)
    return render_pdf(TEMPLATE, receipt_context(payment, language), locale=language)


def receipt_name(payment: TaxPayment) -> str:
    obligation = payment.obligation
    end = obligation.period_end or obligation.due_date
    kind = obligation.kind.replace("_", "-")
    return f"tax-payment-{kind}-{end:%Y-%m-%d}-{payment.public_id.hex[:8]}.pdf"


def _store(payment: TaxPayment, data: bytes) -> Any:
    from numo9.files.models import DocumentSource
    from numo9.files.services import store_received

    obligation = payment.obligation
    document = store_received(
        payment.organisation, receipt_name(payment), data, source=DocumentSource.UPLOAD
    )
    end = obligation.period_end or obligation.due_date
    span = (
        f"{obligation.period_start:%Y-%m-%d}/{obligation.period_end:%Y-%m-%d}"
        if obligation.period_start and obligation.period_end
        else f"{end:%Y-%m-%d}"
    )
    document.tags = [RECEIPT_TAG, obligation.kind, span]
    document.period = f"{end:%Y-%m}"
    document.tax_year = end.year
    document.save(update_fields=["tags", "period", "tax_year", "updated_at"])
    return document


def issue_receipt(payment: TaxPayment) -> TaxPayment:
    """Store the receipt of a confirmed payment once (module docstring)."""
    with org_context(payment.organisation), transaction.atomic():
        current: TaxPayment = (
            TaxPayment.objects.select_for_update(of=("self",))
            .select_related("obligation", "journal", "source_account", "organisation")
            .get(pk=payment.pk)
        )
        if current.receipt_id is not None:
            return current
        if current.status != PaymentStatus.CONFIRMED:
            raise TaxPaymentError.on(
                "status",
                _("A receipt is made once the payment is confirmed."),
                "taxpayments.receipt.not_confirmed",
            )
        current.receipt = _store(current, receipt_pdf(current))
        current.save(update_fields=["receipt", "updated_at"])
        return current


def queue_receipt(payment: TaxPayment) -> None:
    """``AFTER_CONFIRMED`` hook: the receipt job, once per payment (module docstring)."""
    from numo9.jobs.runtime import start_job

    from .tasks import receipt_job

    if payment.receipt_id is not None:
        return
    start_job(
        receipt_job,
        organisation=payment.organisation,
        key=str(payment.public_id),
        payment=str(payment.public_id),
    )
