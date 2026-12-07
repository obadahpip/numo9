"""Failed automatic collections: the retry policy and the notices (P-04-T08).

``on_failed_attempt(row, day, message)`` — an attempt was refused: a card declined when the
off-session intent was created (T07), or ``payment_intent.payment_failed`` of a debit / card
(``on_payment_failed``, a ``FAILURE_LISTENERS`` entry — the P-02-T08 PAD handler still reverses
anything posted, but leaves the notices to this module for automatic collections).

- **Retry** while the attempts so far are ≤ the organisation's retries (``retry_policy``: default 2
  retries, 3 days apart): the row is ``scheduled`` again for ``day + retry_days`` — the tick (T07)
  charges it then, once that day (``mandate:rev:date`` key).
- **Stop** after the last one: ``stopped`` / ``retries_exhausted``.
- Each failure tells the organisation's owners and admins (``payments.collection_failed``, in-app
  + email: customer, invoice, amount, reason, the next try or "no more") and emails the payer in
  their language (``payment_collection_failed`` EN / FR: the reason and the next date, or — when
  it stopped — the invoice's pay link to pay another way).
"""

from __future__ import annotations

import datetime as dt
import logging
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext_lazy as _

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text

from .models import AutoCollection, CollectionStatus, OnlinePayment

logger = logging.getLogger("numo9.payments")
FAILED_EVENT = "payments.collection_failed"
PAYER_KIND = "payments.collection_failed"

register_event(
    FAILED_EVENT, NotificationCategory.SYSTEM, title_key="notifications.payments.collection_failed"
)
register_text(
    "notifications.payments.collection_failed",
    _("Automatic payment of invoice %(number)s failed"),
    _(
        "%(customer)s's automatic payment of %(amount)s for invoice %(number)s failed "
        "(%(reason)s). %(next)s"
    ),
)


def _money(value: Decimal, locale: str) -> str:
    from numo9.documents.formatting import format_money

    return str(format_money(value, locale))


def _email_payer(row: AutoCollection, amount: Decimal, reason: str, retry_on: Any) -> int:
    from numo9.documents.formatting import format_date
    from numo9.notifications.mail import queue_email
    from numo9.notifications.templating import render_email
    from numo9.sales.current import current_number
    from numo9.sales.email import invoice_recipients

    from .chain import invoice_pay_url

    invoice = row.invoice
    recipients = invoice_recipients(invoice)
    if not recipients:
        return 0
    locale = (invoice.contact.language or "en-ca").lower()
    context = {
        "number": current_number(invoice),
        "amount": f"{_money(amount, locale)} {invoice.currency}",
        "reason": reason,
        "retry_on": format_date(retry_on, locale) if retry_on else "",
        "link": "" if retry_on else invoice_pay_url(invoice),
    }
    email = render_email(
        "payment_collection_failed", context, language=locale, organisation=row.organisation
    )
    for address in recipients:
        queue_email(
            address,
            email.subject,
            email.text,
            html=email.html,
            organisation=row.organisation,
            kind=PAYER_KIND,
            language=email.language,
            metadata={"invoice": str(invoice.public_id)},
        )
    return len(recipients)


def on_failed_attempt(row: AutoCollection, day: dt.date, message: str) -> None:
    from django.utils.translation import gettext as gettext_now

    from numo9.notifications.services import notify
    from numo9.sales.current import current_number, open_balance

    from .handlers import recipients
    from .preferences import retry_policy

    policy = retry_policy(row.organisation)
    reason = message[:255] or str(_("refused by the bank"))
    retry_on = None
    if row.attempts <= policy["retries"]:
        retry_on = day + dt.timedelta(days=policy["retry_days"])
        row.status, row.next_attempt_on, row.stop_reason = CollectionStatus.SCHEDULED, retry_on, ""
    else:
        row.status, row.next_attempt_on = CollectionStatus.STOPPED, None
        row.stop_reason = "retries_exhausted"
    row.last_error = reason
    row.save(update_fields=["status", "next_attempt_on", "stop_reason", "last_error", "updated_at"])
    invoice = row.invoice
    amount = open_balance(invoice)
    next_text = (
        gettext_now("We'll try again on %(date)s.") % {"date": retry_on.isoformat()}
        if retry_on
        else gettext_now("No more attempts: the customer was emailed a pay link.")
    )
    notify(
        FAILED_EVENT,
        recipients(row.organisation),
        params={
            "customer": invoice.contact.display_name,
            "number": current_number(invoice),
            "amount": f"{amount:.2f} {invoice.currency}",
            "reason": reason,
            "next": next_text,
        },
        link=f"/o/{row.organisation.public_id}/sales/invoices/{invoice.public_id}",
        organisation=row.organisation,
    )
    sent = _email_payer(row, amount, reason, retry_on)
    logger.info(
        "payments.autocollect.failed",
        extra={
            "collection": row.pk,
            "attempt": row.attempts,
            "retry_on": retry_on.isoformat() if retry_on else "",
            "payer_emails": sent,
        },
    )


def on_payment_failed(payment: OnlinePayment, before: str) -> None:
    """``invoice_payments.FAILURE_LISTENERS``: a failed charge of an automatic collection."""
    from .autocollect import today_of

    if payment.mandate_id is None:
        return
    row = AutoCollection.objects.select_for_update().filter(invoice=payment.invoice).first()
    if row is None or row.status != CollectionStatus.PROCESSING:
        return
    on_failed_attempt(row, today_of(payment.organisation), payment.failure_message)


def register() -> None:
    from .invoice_payments import FAILURE_LISTENERS

    if on_payment_failed not in FAILURE_LISTENERS:
        FAILURE_LISTENERS.append(on_payment_failed)
