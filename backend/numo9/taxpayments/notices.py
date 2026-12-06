"""Tax-payment notifications (G-09-T20 / T21 / T23) — A-07 events, in-app and email, to the
organisation's owners and admins (and accountant delegates), in their language:

- ``tax.payment_due`` — an obligation due in 3 business days / today (reminders);
- ``tax.payment_scheduled_today`` — a scheduled payment on the assisted route: pay it today;
- ``tax.payment_needs_review`` — a scheduled payment whose amount changed (not sent);
- ``tax.payment_failed`` — a payment failed: still owing, with the assisted route suggested.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as _

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text

DUE_EVENT = "tax.payment_due"
SCHEDULED_EVENT = "tax.payment_scheduled_today"
REVIEW_EVENT = "tax.payment_needs_review"
FAILED_EVENT = "tax.payment_failed"
RECIPIENT_ROLES: tuple[str, ...] = ("owner", "admin", "accountant_delegate")

register_event(DUE_EVENT, NotificationCategory.REMINDERS, title_key="notifications.tax.due")
register_text(
    "notifications.tax.due",
    _("%(obligation)s — %(amount)s due %(due_date)s"),
    _(
        "%(obligation)s (%(account)s) has %(amount)s owing, due on %(due_date)s. Pay it from Tax "
        "payments, or on the CRA or Revenu Québec site and record it."
    ),
)
register_event(
    SCHEDULED_EVENT, NotificationCategory.REMINDERS, title_key="notifications.tax.scheduled"
)
register_text(
    "notifications.tax.scheduled",
    _("Pay %(obligation)s today: %(amount)s"),
    _(
        "You scheduled %(amount)s for %(obligation)s today. Pay it on the agency's site and "
        "record the payment in Tax payments."
    ),
)
register_event(REVIEW_EVENT, NotificationCategory.APPROVALS, title_key="notifications.tax.review")
register_text(
    "notifications.tax.review",
    _("Review the scheduled payment of %(obligation)s"),
    _(
        "The amount owing changed from %(old)s to %(new)s after the payment was scheduled. "
        "It won't be sent until someone checks it."
    ),
)
register_event(
    FAILED_EVENT,
    NotificationCategory.REMINDERS,
    title_key="notifications.tax.failed",
    mandatory=True,
)
register_text(
    "notifications.tax.failed",
    _("The payment of %(obligation)s didn't go through"),
    _(
        "%(reason)s %(amount)s is still owing, due %(due_date)s. Try again, or pay on the CRA or "
        "Revenu Québec site and record the payment in Tax payments."
    ),
)


def recipients(organisation: Any) -> list[Any]:
    from numo9.tenancy.models import OrganisationMember

    return [
        member.user
        for member in OrganisationMember.objects.filter(
            organisation=organisation, role__in=RECIPIENT_ROLES
        )
        .select_related("user")
        .order_by("id")
    ]


def link(obligation: Any) -> str:
    return f"/o/{obligation.organisation.public_id}/tax/payments?obligation={obligation.public_id}"


def params(obligation: Any, **extra: Any) -> dict[str, Any]:
    from numo9.documents.formatting import format_money

    return {
        "obligation": obligation.label,
        "account": obligation.program_account or "—",
        "amount": format_money(obligation.balance),
        "due_date": obligation.due_date.isoformat(),
        **extra,
    }


def send(event: str, obligation: Any, **extra: Any) -> int:
    """Notify the organisation's recipients; the number notified."""
    from numo9.notifications.services import notify

    people = recipients(obligation.organisation)
    if people:
        notify(
            event,
            people,
            organisation=obligation.organisation,
            params=params(obligation, **extra),
            link=link(obligation),
        )
    return len(people)
