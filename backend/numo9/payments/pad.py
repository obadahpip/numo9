"""Pre-authorized debit (PAD) payments of invoices (P-02-T08).

A PAD (ACSS debit) payment is ``processing`` for days before it clears: AR is **not** reduced until
``payment_intent.succeeded`` (P-02-T07); meanwhile ``pending_online(invoice)`` gives the count and
amount the invoice page and the pay page show as "Payment pending" (not deducted from the amount
due).

When a PAD payment fails (``payment_intent.payment_failed`` — the bank returned it, even days
after Stripe reported it succeeded), ``on_failure``:

1. reverses what was posted, if anything: the D-05 payment is voided (``delete_payment``: its
   allocation removed, its journal reversed — AR is owed again), the online payment stays
   ``failed``;
2. tells the organisation's owners and admins (``payments.pad_failed``, in-app + email);
3. emails the payer (the customer's billing contacts) in their language, from the organisation's
   sender, with a new pay link for what is still due.

Card failures need none of this (the payer sees the decline on the page).
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any

from django.db.models import Count, Sum
from django.utils.translation import gettext_lazy as _

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text

from .models import OnlinePayment, OnlinePaymentStatus

logger = logging.getLogger("numo9.payments")

PAD_FAILED = "payments.pad_failed"
PAD = "acss_debit"
register_event(
    PAD_FAILED, NotificationCategory.SYSTEM, title_key="notifications.payments.pad_failed"
)
register_text(
    "notifications.payments.pad_failed",
    _("A pre-authorized debit for invoice %(number)s failed"),
    _(
        "The bank returned %(customer)s's payment of %(amount)s for invoice %(number)s. "
        "%(amount_due)s is owed again; the customer was emailed a new pay link."
    ),
)


def pending_online(invoice: Any) -> dict[str, Any]:
    """Online payments of the invoice still processing (PAD): ``{count, amount}``."""
    rows = OnlinePayment.objects.filter(
        invoice=invoice, status=OnlinePaymentStatus.PROCESSING
    ).aggregate(count=Count("id"), amount=Sum("amount"))
    return {"count": int(rows["count"] or 0), "amount": f"{Decimal(rows['amount'] or 0):.2f}"}


def _money(value: Decimal, locale: str) -> str:
    from numo9.documents.formatting import format_money

    return str(format_money(value, locale))


def _email_payer(payment: OnlinePayment, reason: str) -> int:
    from numo9.notifications.mail import queue_email
    from numo9.notifications.templating import render_email
    from numo9.sales.current import current_number, open_balance
    from numo9.sales.email import invoice_recipients

    from .paylinks import issue_link, pay_url

    invoice = payment.invoice
    recipients = invoice_recipients(invoice)
    if not recipients:
        return 0
    allow = bool(payment.pay_link and payment.pay_link.allow_partial)
    _link, token = issue_link(invoice, allow_partial=allow)
    from numo9.i18n.documents import email_locale

    locale = email_locale(invoice.contact, invoice.organisation)
    context = {
        "number": current_number(invoice),
        "amount": _money(payment.amount, locale),
        "amount_due": _money(open_balance(invoice), locale),
        "reason": reason,
        "link": pay_url(token),
    }
    email = render_email("pad_failed", context, language=locale, organisation=payment.organisation)
    for address in recipients:
        queue_email(
            address,
            email.subject,
            email.text,
            html=email.html,
            organisation=payment.organisation,
            kind=PAD_FAILED,
            language=email.language,
            metadata={"invoice": str(invoice.public_id)},
        )
    return len(recipients)


def on_failure(payment: OnlinePayment, before: str) -> None:
    from numo9.notifications.services import notify
    from numo9.sales.current import current_number, open_balance
    from numo9.sales.payment_changes import delete_payment

    from .handlers import recipients as org_recipients

    is_pad = payment.method == PAD or before == OnlinePaymentStatus.PROCESSING
    if not is_pad:
        return
    posted = payment.d05_payment
    if posted is not None and posted.status != "void":
        delete_payment(posted, None, reason=str(_("Pre-authorized debit returned by the bank")))
        payment.status = OnlinePaymentStatus.FAILED
        payment.save(update_fields=["status", "updated_at"])
    if payment.mandate_id is not None:
        return  # an automatic collection: its retry and notices are failures.py (P-04-T08)
    invoice = payment.invoice
    invoice.refresh_from_db()
    notify(
        PAD_FAILED,
        org_recipients(payment.organisation),
        params={
            "number": current_number(invoice),
            "customer": invoice.contact.display_name,
            "amount": f"{payment.amount:.2f} {payment.currency}",
            "amount_due": f"{open_balance(invoice):.2f} {payment.currency}",
        },
        link=f"/o/{payment.organisation.public_id}/sales/invoices/{invoice.public_id}",
        organisation=payment.organisation,
    )
    sent = _email_payer(payment, payment.failure_message)
    logger.info(
        "payments.pad.failed", extra={"payment": str(payment.public_id), "payer_emails": sent}
    )


def register() -> None:
    from .invoice_payments import FAILURE_LISTENERS

    if on_failure not in FAILURE_LISTENERS:
        FAILURE_LISTENERS.append(on_failure)
