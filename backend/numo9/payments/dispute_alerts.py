"""Disputes needing a response: the alert and the dashboard tile (P-05-T09).

``alert_disputes(now)`` — the Celery beat job ``numo9.payments.dispute_alerts`` (every 15 minutes:
"within one job cycle" of Stripe's event): in each organisation that takes online payments (its
own Stripe account, or a practice's billing organisation whose sales go through the practice's
account), every dispute that **needs a response** and hasn't been announced yet tells the owners
and admins — in the app and by email, mandatory (money is held and a deadline runs):
"Dispute needs a response by <date>" with the customer, invoice, amount, days left and the link to
the dispute (its evidence checklist). ``notified_at`` keeps it to once per dispute.

``disputes_tile(organisation, user, today)`` — the K-05 widget ``disputes``: how many disputes need
a response, the first five by deadline (customer, invoice, amount, due date, days left, link) and
the link to Sales ▸ Refunds & disputes. Feature ``accounting.online_payments.read``.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import Any

from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text
from numo9.tenancy.context import org_context

from .models import NEEDS_RESPONSE, PaymentDispute

logger = logging.getLogger("numo9.payments")
EVENT = "payments.dispute.needs_response"
KEY = "disputes"
SHOWN = 5

register_event(
    EVENT,
    NotificationCategory.BILLING,
    title_key="notifications.dispute.needs_response",
    mandatory=True,
)
register_text(
    "notifications.dispute.needs_response",
    _("Dispute needs a response by %(date)s"),
    _(
        "%(customer)s disputed %(amount)s paid on %(invoice)s. Stripe holds the money; respond "
        "with evidence by %(date)s (%(days)s days left) or the dispute is lost."
    ),
)


def organisations() -> list[Any]:
    """Organisations that take online payments: their own account, or a practice's billing books."""
    from numo9.practice.models import PracticeSettings
    from numo9.tenancy.models import Organisation

    from .models import PaymentGatewayAccount

    own = PaymentGatewayAccount.objects.filter(organisation__isnull=False).values("organisation")
    practices = PaymentGatewayAccount.objects.filter(practice__isnull=False).values("practice")
    books = PracticeSettings._base_manager.filter(
        practice__in=practices, billing_organisation__isnull=False
    ).values("billing_organisation")
    return list(Organisation.objects.filter(pk__in=own) | Organisation.objects.filter(pk__in=books))


def days_left(due: dt.datetime | None, now: dt.datetime) -> int | None:
    from .refunds_api import days_left as left

    return left(due, now)


def _link(dispute: PaymentDispute) -> str:
    return (
        f"/o/{dispute.organisation.public_id}/sales/refunds-disputes/disputes/{dispute.public_id}"
    )


def alert_disputes(now: dt.datetime | None = None) -> int:
    """Announce every dispute needing a response, once (module docstring); returns how many."""
    from numo9.notifications.services import notify

    from .handlers import recipients

    now = now or timezone.now()
    told = 0
    for organisation in organisations():
        with org_context(organisation):
            waiting = PaymentDispute.objects.filter(
                status__in=NEEDS_RESPONSE, notified_at__isnull=True
            ).select_related("payment", "payment__invoice", "payment__invoice__contact")
            for dispute in waiting:
                due = dispute.evidence_due_by
                notify(
                    EVENT,
                    recipients(organisation),
                    params={
                        "customer": dispute.payment.invoice.contact.display_name,
                        "invoice": dispute.payment.invoice.number,
                        "amount": f"{dispute.amount:.2f} {dispute.currency}",
                        "date": due.date().isoformat() if due else "—",
                        "days": days_left(due, now) if due else "—",
                    },
                    link=_link(dispute),
                    organisation=organisation,
                )
                dispute.notified_at = now
                dispute.save(update_fields=["notified_at", "updated_at"])
                told += 1
    if told:
        logger.info("payments.dispute.alerted", extra={"count": told})
    return told


def disputes_tile(organisation: Any, user: Any = None, today: Any = None) -> dict[str, Any]:
    now = timezone.now()
    with org_context(organisation):
        rows = list(
            PaymentDispute.objects.filter(status__in=NEEDS_RESPONSE)
            .select_related("payment", "payment__invoice", "payment__invoice__contact")
            .order_by("evidence_due_by", "id")
        )
    return {
        "count": len(rows),
        "items": [
            {
                "id": str(d.public_id),
                "customer": d.payment.invoice.contact.display_name,
                "invoice": d.payment.invoice.number,
                "amount": f"{d.amount:.2f}",
                "currency": d.currency,
                "due_date": d.evidence_due_by.date().isoformat() if d.evidence_due_by else None,
                "days_left": days_left(d.evidence_due_by, now),
                "href": _link(d),
            }
            for d in rows[:SHOWN]
        ],
        "href": f"/o/{organisation.public_id}/sales/refunds-disputes",
    }


def register() -> None:
    """The widget in the K-05 library and its data service."""
    from numo9.dashboard.data import register_service
    from numo9.dashboard.widgets import LIBRARY, WidgetType

    LIBRARY[KEY] = WidgetType(
        KEY,
        _("Disputes needing a response"),
        _("Card disputes waiting for your evidence, with their deadlines."),
        "accounting.online_payments.read",
    )
    register_service(KEY, lambda org, user, settings, today: disputes_tile(org, user, today))
