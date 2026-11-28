"""Invoice reminders — a step's escalation (D-07-T05).

A step's ``escalation`` lists what it does besides reminding the customer
(``ReminderEscalation``):

- ``notify_owner`` — the organisation's owners are told (``sales.reminder.escalated``: in the
  app, and by email if they chose it), with the invoice, what is still owing and the link;
- ``notify_salesperson`` — the person who raised the invoice, while still a member of the
  organisation (the owners otherwise);
- ``credit_hold`` — the customer goes on credit hold (``contacts.credit.set_credit_hold``, with
  the invoice and the step as the reason): in block mode a new invoice then needs an approved
  override, in warn mode it carries a warning, until someone releases the hold.

``escalate(log, step)`` runs after the daily run logs a step (D-07-T04) — when the reminder went
out (``sent`` / ``would_send``) or could not reach the customer (no address, no number, the
customer opted out of reminders): the step's day came and the invoice is still owing. It does
nothing for a step skipped because the invoice needs no chasing (disputed, paused, under the
minimum, covered by credit) or superseded / missed. What was done is kept on the log row
(``ReminderLog.escalations``).
"""

from __future__ import annotations

from typing import Any

from django.utils import translation
from django.utils.translation import gettext as _

from numo9.documents.formatting import format_date, format_money

from .models import (
    ReminderEscalation,
    ReminderLog,
    ReminderLogStatus,
    ReminderStep,
)

#: Skips that still escalate: the customer was not reached, but the invoice is owing.
UNREACHED = frozenset({"no_email", "no_phone", "opted_out"})
DELIVERED = frozenset({ReminderLogStatus.SENT, ReminderLogStatus.WOULD_SEND})


def should_escalate(log: ReminderLog) -> bool:
    if log.status in DELIVERED:
        return True
    return log.status == ReminderLogStatus.SKIPPED and log.reason in UNREACHED


def owners(organisation: Any) -> list[Any]:
    from numo9.tenancy.models import OrganisationMember

    members = OrganisationMember.objects.filter(organisation=organisation, role="owner")
    return [m.user for m in members.select_related("user").order_by("pk") if m.user.is_active]


def salesperson(invoice: Any) -> list[Any]:
    """Who raised the invoice, while still a member; the owners otherwise."""
    from numo9.tenancy.models import OrganisationMember

    author = invoice.created_by
    if (
        author is not None
        and author.is_active
        and OrganisationMember.objects.filter(
            organisation=invoice.organisation, user=author
        ).exists()
    ):
        return [author]
    return owners(invoice.organisation)


def step_label(offset_days: int) -> str:
    if offset_days < 0:
        return _("%(days)s days before the due date") % {"days": -offset_days}
    if offset_days == 0:
        return _("due date")
    return _("%(days)s days overdue") % {"days": offset_days}


def _hold_reason(log: ReminderLog) -> str:
    return _("invoice %(number)s, %(step)s reminder") % {
        "number": log.number,
        "step": step_label(log.offset_days),
    }


def _invoice_link(log: ReminderLog) -> str:
    invoice = log.invoice
    return f"/o/{invoice.organisation.public_id}/sales/invoices/{invoice.public_id}"


def escalate(log: ReminderLog, step: ReminderStep) -> list[str]:
    """Carry out the step's escalation for the logged reminder (module docstring)."""
    from numo9.contacts.credit import set_credit_hold
    from numo9.notifications.services import notify

    actions = [a for a in (step.escalation or []) if a in ReminderEscalation.values]
    if not actions or not should_escalate(log):
        return []
    invoice = log.invoice
    organisation = invoice.organisation
    done: list[str] = []
    language = organisation.locale or "en-ca"
    with translation.override(language):
        if ReminderEscalation.CREDIT_HOLD in actions:
            set_credit_hold(invoice.contact, True, reason=_hold_reason(log))
            done.append(ReminderEscalation.CREDIT_HOLD.value)
        people: list[Any] = []
        if ReminderEscalation.NOTIFY_OWNER in actions:
            people += owners(organisation)
            done.append(ReminderEscalation.NOTIFY_OWNER.value)
        if ReminderEscalation.NOTIFY_SALESPERSON in actions:
            people += salesperson(invoice)
            done.append(ReminderEscalation.NOTIFY_SALESPERSON.value)
        if people:
            held = (
                _("The customer is now on credit hold.")
                if ReminderEscalation.CREDIT_HOLD in done
                else ""
            )
            notify(
                "sales.reminder.escalated",
                people,
                organisation=organisation,
                params={
                    "number": log.number,
                    "contact": invoice.contact.display_name,
                    "amount": f"{format_money(log.amount_due, language)} {invoice.currency}",
                    "step": step_label(log.offset_days),
                    "date": format_date(log.scheduled_for, language),
                    "actions": held,
                },
                link=_invoice_link(log),
            )
    log.escalations = done
    log.save(update_fields=["escalations", "updated_at"])
    return done
