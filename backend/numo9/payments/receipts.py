"""Receipts of online invoice payments (P-02-T10, gap 42).

``issue_receipt(payment)`` — run by the task ``numo9.payments.issue_receipt`` that the success
handler schedules when the payment's transaction commits (``schedule_receipt``), once per payment:

1. a receipt number ``R-<year>-<nnnn>`` (per organisation and year, under a lock);
2. the PDF on the document baseline (Letter, inch margins — ``payments/receipt.html``) in the
   **customer's language** (EN / FR translation keys): organisation, receipt number, date,
   customer, invoice number (current revision), masked method, amount, balance remaining;
3. stored as a file of the organisation (A-06 ``store_received``) and attached to the invoice — it
   appears in the organisation's Documents and on the invoice; the pay page's "Download receipt"
   serves this same file (P-02-T14);
4. emailed to the customer's billing contacts from the **organisation's sender** (A-07 queue: the
   verified custom domain when there is one) with the template ``payment_receipt`` in the
   contact's language, the PDF attached.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone

from .models import OnlinePayment

logger = logging.getLogger("numo9.payments")
KIND = "payments.receipt"


def _number(payment: OnlinePayment, year: int) -> str:
    from numo9.tenancy.models import Organisation

    Organisation.objects.select_for_update().filter(pk=payment.organisation_id).first()
    taken = OnlinePayment.objects.filter(receipt_number__startswith=f"R-{year}-").count()
    return f"R-{year}-{taken + 1:04d}"


def receipt_context(payment: OnlinePayment) -> dict[str, Any]:
    from numo9.sales.current import current_number, open_balance
    from numo9.sales.pdf import _accent, _customer, _issuer

    invoice = payment.invoice
    paid_on = (
        timezone.localdate(payment.succeeded_at) if payment.succeeded_at else timezone.localdate()
    )
    number, remaining = current_number(invoice), open_balance(invoice)
    if payment.statement_link_id is not None and payment.d05_payment_id is not None:
        # D-08-T07: a statement payment — the invoices it paid, what the contact still owes
        from .statement_links import open_items

        paid = payment.d05_payment.allocations.filter(  # type: ignore[union-attr]
            deleted_at__isnull=True
        ).select_related("invoice")
        number = ", ".join(current_number(row.invoice) for row in paid) or number
        link = payment.statement_link
        remaining = sum(
            (balance for _i, balance in open_items(link.contact, link.currency)),  # type: ignore[union-attr]
            Decimal("0.00"),
        )
    return {
        "issuer": _issuer(payment.organisation, paid_on),
        "accent": _accent(payment.organisation),
        "customer": _customer(invoice),
        "receipt_number": payment.receipt_number,
        "paid_on": paid_on,
        "invoice_number": number,
        "method": payment.method_detail or payment.method or "Stripe",
        "amount": Decimal(payment.amount),
        "currency": payment.currency,
        "remaining": remaining,
    }


def render_receipt(payment: OnlinePayment) -> bytes:
    from numo9.documents.pdf import render_pdf
    from numo9.i18n.documents import document_locales

    return render_pdf(
        "payments/receipt.html",
        receipt_context(payment),
        locale=document_locales(payment.invoice.contact, payment.organisation).primary,
    )


def issue_receipt(payment: OnlinePayment) -> OnlinePayment:
    from numo9.documents.formatting import format_date, format_money
    from numo9.files.attachments import attach
    from numo9.files.models import DocumentSource
    from numo9.files.services import store_received
    from numo9.i18n.documents import email_locale
    from numo9.notifications.mail import queue_email
    from numo9.notifications.templating import render_email
    from numo9.sales.email import invoice_recipients

    if payment.receipt_document_id is not None:
        return payment
    with transaction.atomic():
        year = timezone.localdate().year
        payment.receipt_number = _number(payment, year)
        payment.save(update_fields=["receipt_number", "updated_at"])
        pdf = render_receipt(payment)
        name = f"receipt-{payment.receipt_number}.pdf"
        document = store_received(payment.organisation, name, pdf, source=DocumentSource.UPLOAD)
        attach(document, "sales.Invoice", payment.invoice.public_id)
        payment.receipt_document = document
        recipients = invoice_recipients(payment.invoice)
        if recipients:
            context = receipt_context(payment)
            locale = email_locale(payment.invoice.contact, payment.organisation)
            values = {
                "number": context["invoice_number"],
                "amount": f"{format_money(context['amount'], locale)} {payment.currency}",
                "paid_on": format_date(context["paid_on"], locale),
                "method": context["method"],
                "remaining": f"{format_money(context['remaining'], locale)} {payment.currency}",
                "remaining_due": context["remaining"] > 0,
                "receipt_number": payment.receipt_number,
            }
            email = render_email(
                "payment_receipt", values, language=locale, organisation=payment.organisation
            )
            attachment = {
                "key": document.file_key,
                "filename": name,
                "content_type": "application/pdf",
            }
            for address in recipients:
                queue_email(
                    address,
                    email.subject,
                    email.text,
                    html=email.html,
                    organisation=payment.organisation,
                    kind=KIND,
                    language=email.language,
                    attachments=[attachment],
                    metadata={"invoice": str(payment.invoice.public_id)},
                )
            payment.receipt_sent_at = timezone.now()
        payment.save(update_fields=["receipt_document", "receipt_sent_at", "updated_at"])
    logger.info("payments.receipt.issued", extra={"payment": str(payment.public_id)})
    return payment


def schedule_receipt(payment: OnlinePayment) -> None:
    """After the payment's transaction commits, issue the receipt in a task (a PDF or email
    problem never fails or delays the posting of the payment; the task retries)."""
    from .tasks import issue_receipt_task

    pk, organisation = payment.pk, payment.organisation_id
    transaction.on_commit(lambda: issue_receipt_task.delay(pk, organisation))


def register() -> None:
    from .invoice_payments import SUCCESS_LISTENERS

    if schedule_receipt not in SUCCESS_LISTENERS:
        SUCCESS_LISTENERS.append(schedule_receipt)
