"""Tax-payment notifications (G-09-T20 / T21 / T23 / T33) — A-07 events, in-app and email, to the
organisation's owners and admins (and accountant delegates), in their language; emails go from
the organisation's verified sending domain (A-07 ``domains.sender_for``):

- ``tax.payment_due`` — an obligation due in 3 business days / today (reminders);
- ``tax.payment_scheduled_today`` — a scheduled payment on the assisted route: pay it today;
- ``tax.payment_needs_review`` — a scheduled payment whose amount changed (not sent);
- ``tax.payment_failed`` — a payment failed: still owing, with the assisted route suggested;
- ``tax.payment_needs_approval`` (G-09-T33) — a payment over the initiator's limit waits: to the
  people who may approve it (``tax.payments.approve``), never the initiator;
- ``tax.payment_confirmed`` (G-09-T33) — confirmed with the confirmation number (the receipt
  follows in Documents).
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


APPROVAL_EVENT = "tax.payment_needs_approval"
CONFIRMED_EVENT = "tax.payment_confirmed"

register_event(
    APPROVAL_EVENT, NotificationCategory.APPROVALS, title_key="notifications.tax.needs_approval"
)
register_text(
    "notifications.tax.needs_approval",
    _("Approve the payment of %(obligation)s: %(amount)s"),
    _(
        "%(person)s prepared a payment of %(amount)s for %(obligation)s (%(account)s), due "
        "%(due_date)s. It is over their approval limit: nothing is sent until you approve it."
    ),
)
register_event(
    CONFIRMED_EVENT, NotificationCategory.REMINDERS, title_key="notifications.tax.confirmed"
)
register_text(
    "notifications.tax.confirmed",
    _("Payment confirmed: %(obligation)s"),
    _(
        "%(amount)s for %(obligation)s (%(account)s) is confirmed, confirmation %(confirmation)s. "
        "It is posted to your books and the receipt is in Documents."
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


def approvers(payment: Any) -> list[Any]:
    """Members who may approve ``payment`` (``tax.payments.approve``), never its initiator."""
    from numo9.rbac.resolver import has_perm
    from numo9.tenancy.models import OrganisationMember

    from .permissions import PAYMENTS_APPROVE

    organisation = payment.organisation
    return [
        member.user
        for member in OrganisationMember.objects.filter(organisation=organisation)
        .select_related("user")
        .order_by("id")
        if member.user_id != payment.initiated_by_id
        and has_perm(member.user, organisation, PAYMENTS_APPROVE.key)
    ]


def payment_link(payment: Any) -> str:
    return f"/o/{payment.organisation.public_id}/tax/payments/{payment.public_id}"


def needs_approval(payment: Any) -> int:
    """Tell the approvers a payment waits for them (G-09-T33)."""
    from numo9.documents.formatting import format_money
    from numo9.notifications.services import notify

    people = approvers(payment)
    if people:
        notify(
            APPROVAL_EVENT,
            people,
            organisation=payment.organisation,
            params=params(
                payment.obligation,
                amount=format_money(payment.amount),
                person=payment.initiated_by.name if payment.initiated_by else "Numo9",
            ),
            link=payment_link(payment),
        )
    return len(people)


def on_confirmed(payment: Any) -> None:
    """``AFTER_CONFIRMED`` hook: the confirmation notice (G-09-T33)."""
    from numo9.documents.formatting import format_money
    from numo9.notifications.services import notify

    people = recipients(payment.organisation)
    if people:
        notify(
            CONFIRMED_EVENT,
            people,
            organisation=payment.organisation,
            params=params(
                payment.obligation,
                amount=format_money(payment.amount),
                confirmation=payment.confirmation_no,
            ),
            link=payment_link(payment),
        )
