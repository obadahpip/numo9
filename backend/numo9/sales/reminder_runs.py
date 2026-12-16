"""Invoice reminders — the daily run (D-07-T04).

The job ``numo9.sales.invoice_reminders`` runs **hourly** (beat): organisations' days and sending
windows start at different UTC hours. For each organisation whose default reminder schedule is
active, ``run_reminders(organisation, now)``:

1. checks the **sending window** in the organisation's time zone — between the schedule's
   ``window_start`` and ``window_end``, on a business day (Monday to Friday, not a federal
   statutory holiday, ``tax.holidays``) when ``business_days_only`` — else does nothing; the next
   hour in the window picks the work up;
2. takes the open posted invoices (approved, sent, partially paid) with a due date; for each, the
   active steps whose day (due date + offset) has come and that have **no log row yet** for the
   invoice — one row per (invoice, step), enforced by the database (``ReminderLog``), so a step
   runs once for an invoice whatever the number of runs, workers or restarts;
3. sends only the **latest** step due (all its channels): an earlier step still unlogged —
   because the schedule was created late, or the job was down — is logged ``superseded``; a
   latest step more than ``STALE_DAYS`` past its day is logged ``missed`` rather than sent late;
4. checks eligibility (``sales.reminders``: paid, void, disputed, opted out, paused, below the
   step's minimum, covered by credit) and logs ``skipped`` with the reason when it fails;
5. caps what one customer receives: at most ``daily_cap_per_contact`` reminders a local day
   (sent or recorded); over the cap the step waits — no log row — for the next day;
6. sends through the step's channel (``reminder_channels``) and logs the result — ``sent``,
   ``would_send`` (text channels without a provider), ``skipped`` (``no_email`` / ``no_phone``),
   or ``failed`` (an error in the channel; the run goes on with the next invoice);
7. carries out the step's escalation (``reminder_escalation``, D-07-T05): notify the owner or
   the salesperson, put the customer on credit hold.

The reminder is rendered in the customer's language with the **current revision's** number and
open balance (``reminder_templates.reminder_context``) and the "View invoice" link of the
invoice's latest email (it always opens the current revision, D-03b-T23).
"""

from __future__ import annotations

import datetime as dt
import logging
from collections import Counter
from dataclasses import dataclass, field
from typing import Any
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone

from numo9.tenancy.context import org_context

from .models import (
    Invoice,
    InvoiceStatus,
    ReminderLog,
    ReminderLogStatus,
    ReminderSchedule,
    ReminderStep,
)
from .reminder_channels import ReminderMessage, ReminderResult, reminder_channel
from .reminder_escalation import escalate
from .reminder_templates import reminder_context
from .reminders import Eligibility, eligibility

logger = logging.getLogger("numo9.sales.reminders")

JOB = "numo9.sales.invoice_reminders"
#: A step whose day is more than this many days past is logged ``missed``, not sent late.
STALE_DAYS = 7
OPEN = (InvoiceStatus.APPROVED, InvoiceStatus.SENT, InvoiceStatus.PARTIALLY_PAID)
SUPERSEDED = "superseded"
MISSED = "missed"
DELIVERED = (ReminderLogStatus.SENT, ReminderLogStatus.WOULD_SEND)


@dataclass
class RunResult:
    counts: Counter[str] = field(default_factory=Counter)
    logs: list[ReminderLog] = field(default_factory=list)

    def add(self, log: ReminderLog | None, key: str = "") -> None:
        if log is not None:
            self.logs.append(log)
            self.counts[log.status] += 1
        if key:
            self.counts[key] += 1


def active_schedule(organisation: Any) -> ReminderSchedule | None:
    with org_context(organisation):
        found: ReminderSchedule | None = ReminderSchedule.objects.filter(
            is_default=True, is_active=True, deleted_at__isnull=True
        ).first()
        return found


def in_window(schedule: ReminderSchedule, local: dt.datetime) -> bool:
    """Whether ``local`` (organisation time) is inside the schedule's sending window."""
    from numo9.tax.holidays import calendar

    if schedule.business_days_only and not calendar().is_business_day(local.date()):
        return False
    return schedule.window_start <= local.time().replace(tzinfo=None) < schedule.window_end


def step_day(invoice: Invoice, step: ReminderStep) -> dt.date:
    if invoice.due_date is None:
        raise ValueError("Reminder steps count from the due date: the invoice has none.")
    return invoice.due_date + dt.timedelta(days=step.offset_days)


def _language(invoice: Invoice) -> str:
    """The reminder's language: the contact's email language, else its documents' (X-02-T41)."""
    from numo9.i18n.documents import email_locale

    return email_locale(invoice.contact, invoice.organisation)


def view_link(invoice: Invoice) -> str:
    """The "View invoice" link of the invoice's latest email (current revision), or ""."""
    from .email import view_link as link_of

    latest = invoice.emails.order_by("-created_at", "-pk").first()
    return link_of(latest) if latest is not None else ""


def message_for(invoice: Invoice, step: ReminderStep, found: Eligibility) -> ReminderMessage:
    """The reminder of ``step`` for ``invoice``: the template's values, with the rendered subject
    and text added for the text channels (they send a short message, not the email)."""
    from numo9.notifications.templating import render_email

    language = _language(invoice)
    context = reminder_context(
        invoice,
        step.offset_days,
        amount_due=found.amount_due,
        link=view_link(invoice),
        language=language,
    )
    if step.channel != "email":
        rendered = render_email(
            step.template, context, language=language, organisation=invoice.organisation
        )
        context = {**context, "subject": rendered.subject, "text": ""}
    return ReminderMessage(
        invoice=invoice,
        contact=invoice.contact,
        template=step.template,
        language=language,
        context=context,
    )


def _log(
    invoice: Invoice,
    step: ReminderStep,
    status: str,
    *,
    reason: str = "",
    found: Eligibility | None = None,
    result: ReminderResult | None = None,
) -> ReminderLog:
    from .current import current_number

    log = ReminderLog(
        organisation=invoice.organisation,
        invoice=invoice,
        step=step,
        contact=invoice.contact,
        offset_days=step.offset_days,
        channel=step.channel,
        template=step.template,
        scheduled_for=step_day(invoice, step),
        status=status,
        reason=reason,
        number=found.number if found and found.number else current_number(invoice),
        amount_due=found.amount_due if found else 0,
        recipients=list(result.recipients) if result else [],
        message_ids=list(result.message_ids) if result else [],
        text=result.text if result else "",
    )
    log.save()
    return log


def _local_day_start(organisation: Any, today: dt.date) -> dt.datetime:
    zone = ZoneInfo(organisation.time_zone)
    return dt.datetime.combine(today, dt.time.min, tzinfo=zone)


def delivered_today(organisation: Any, today: dt.date) -> Counter[int]:
    """Reminders sent or recorded per customer (contact id) since the local midnight."""
    rows = ReminderLog.objects.filter(
        organisation=organisation,
        status__in=DELIVERED,
        created_at__gte=_local_day_start(organisation, today),
    ).values_list("contact_id", flat=True)
    return Counter(rows)


def _deliver(invoice: Invoice, step: ReminderStep, found: Eligibility) -> ReminderLog:
    """Send the step through its channel and log the result (an error is logged ``failed``)."""
    try:
        with transaction.atomic():
            result = reminder_channel(step.channel).send(message_for(invoice, step, found))
            status = {
                "sent": ReminderLogStatus.SENT,
                "would_send": ReminderLogStatus.WOULD_SEND,
            }.get(result.status, ReminderLogStatus.SKIPPED)
            reason = result.reason if status != ReminderLogStatus.WOULD_SEND else ""
            return _log(invoice, step, status, reason=reason, found=found, result=result)
    except IntegrityError:
        raise
    except Exception as error:  # a template or channel failure: this invoice only
        logger.exception(
            "reminder.failed", extra={"invoice": str(invoice.public_id), "step": step.pk}
        )
        return _log(
            invoice, step, ReminderLogStatus.FAILED, reason=type(error).__name__[:40], found=found
        )


def _due(invoice: Invoice, steps: list[ReminderStep], logged: set[int], today: dt.date) -> Any:
    return [s for s in steps if s.pk not in logged and step_day(invoice, s) <= today]


def remind_invoice(
    invoice: Invoice,
    steps: list[ReminderStep],
    today: dt.date,
    sent_today: Counter[int],
    cap: int,
    result: RunResult,
) -> None:
    """The due steps of one invoice (module docstring, 2–6), each in its own transaction."""
    logged = set(
        ReminderLog.objects.filter(invoice=invoice, step__isnull=False).values_list(
            "step_id", flat=True
        )
    )
    due = _due(invoice, steps, logged, today)
    if not due:
        return
    latest = max(s.offset_days for s in due)
    for step in due:
        with transaction.atomic():
            # The invoice row is the lock: two runs at once see each other's log rows.
            locked = (
                Invoice._base_manager.select_for_update(of=("self",))
                .select_related("contact", "organisation", "current_revision")
                .get(pk=invoice.pk)
            )
            if ReminderLog.objects.filter(invoice=locked, step=step).exists():
                continue
            if step.offset_days < latest:
                result.add(_log(locked, step, ReminderLogStatus.SKIPPED, reason=SUPERSEDED))
                continue
            if (today - step_day(locked, step)).days > STALE_DAYS:
                result.add(_log(locked, step, ReminderLogStatus.SKIPPED, reason=MISSED))
                continue
            found = eligibility(locked, step, as_at=today)
            if not found.eligible:
                log = _log(
                    locked, step, ReminderLogStatus.SKIPPED, reason=found.reason, found=found
                )
                escalate(log, step)  # an opted-out customer still owes: the owner hears of it
                result.add(log)
                continue
            if sent_today[locked.contact_id] >= cap:
                result.add(None, "deferred")  # tomorrow: no log row, the step stays due
                continue
            log = _deliver(locked, step, found)
            if log.status in DELIVERED:
                sent_today[locked.contact_id] += 1
            escalate(log, step)  # D-07-T05: notify, credit hold
            result.add(log)


def run_reminders(organisation: Any, now: dt.datetime | None = None) -> RunResult:
    """One organisation's reminders now (module docstring)."""
    from numo9.orgsettings.locks import local_date

    now = now or timezone.now()
    result = RunResult()
    schedule = active_schedule(organisation)
    if schedule is None:
        return result
    local = now.astimezone(ZoneInfo(organisation.time_zone))
    if not in_window(schedule, local):
        result.add(None, "outside_window")
        return result
    today = local_date(organisation, now)
    with org_context(organisation):
        steps = list(
            ReminderStep.objects.filter(
                schedule=schedule, is_active=True, deleted_at__isnull=True
            ).order_by("offset_days", "pk")
        )
        if not steps:
            return result
        latest = today - dt.timedelta(days=min(s.offset_days for s in steps))
        invoices = (
            Invoice.objects.filter(
                status__in=OPEN,
                deleted_at__isnull=True,
                due_date__isnull=False,
                due_date__lte=latest,
            )
            # Invoices every step has run for (long-settled reminders) are left out.
            .annotate(done=Count("reminder_logs", filter=Q(reminder_logs__step__in=steps)))
            .filter(done__lt=len(steps))
            .select_related("contact", "organisation", "current_revision")
            .order_by("due_date", "pk")
        )
        sent_today = delivered_today(organisation, today)
        for invoice in invoices.iterator():
            remind_invoice(
                invoice, steps, today, sent_today, schedule.daily_cap_per_contact, result
            )
    return result


def run_all(now: dt.datetime | None = None) -> dict[str, int]:
    """The hourly job: every organisation (one failing organisation doesn't stop the others)."""
    from numo9.tenancy.models import Organisation

    now = now or timezone.now()
    totals: Counter[str] = Counter()
    for organisation in Organisation.objects.order_by("pk").iterator():
        try:
            totals.update(run_reminders(organisation, now).counts)
        except Exception:  # noqa: BLE001 — logged; the next hour retries this organisation
            logger.exception("reminder.run_failed", extra={"organisation": organisation.pk})
            totals["failed_organisations"] += 1
    return dict(totals)


# ---- a reminder sent by hand (Y-02-T21, the app's "Send reminder") -----------------------------


@dataclass(frozen=True)
class ManualReminder:
    """A reminder someone sends now: the eligibility, the template of the invoice's day (before
    due, due, overdue — ``template_for`` the days from the due date) and the rendered email."""

    found: Eligibility
    offset_days: int
    template: str
    language: str
    recipients: tuple[str, ...]
    subject: str
    text: str
    html: str


def _local_today(invoice: Invoice) -> dt.date:
    from numo9.orgsettings.locks import local_date

    return local_date(invoice.organisation, timezone.now())


def manual_reminder(invoice: Invoice, language: str | None = None) -> ManualReminder:
    """What "Send reminder" would send now (the preview) — nothing is sent or logged."""
    from numo9.i18n.documents import email_locale
    from numo9.notifications.templating import render_email

    from .reminder_channels import email_recipients
    from .reminder_templates import template_for

    found = eligibility(invoice)
    today = _local_today(invoice)
    offset = (today - invoice.due_date).days if invoice.due_date else 0
    template = template_for(offset)
    picked = email_locale(invoice.contact, invoice.organisation, override=language or None)
    context = reminder_context(
        invoice, offset, amount_due=found.amount_due, link=view_link(invoice), language=picked
    )
    email = render_email(template, context, language=picked, organisation=invoice.organisation)
    return ManualReminder(
        found=found,
        offset_days=offset,
        template=template,
        language=email.language,
        recipients=tuple(email_recipients(invoice.contact)),
        subject=email.subject,
        text=email.text,
        html=email.html,
    )


def send_manual_reminder(invoice: Invoice, language: str | None = None) -> ReminderLog:
    """Send the reminder now by email and log it (a log row with no step: the schedule's steps
    still run on their days). The eligibility rules of the daily run apply — paid, void,
    disputed, opted out, paused… refuse with ``sales.reminder.<reason>``; a customer with no
    email address refuses with ``sales.reminder.no_email``."""
    from django.utils.translation import gettext as _

    from .reminders import ReminderRefused

    with org_context(invoice.organisation), transaction.atomic():
        locked = (
            Invoice._base_manager.select_for_update(of=("self",))
            .select_related("contact", "organisation", "current_revision")
            .get(pk=invoice.pk)
        )
        planned = manual_reminder(locked, language)
        if not planned.found.eligible:
            raise ReminderRefused(
                _("This invoice can't be reminded now (%(reason)s).")
                % {"reason": planned.found.reason},
                code=f"sales.reminder.{planned.found.reason}",
            )
        if not planned.recipients:
            raise ReminderRefused(
                _("The customer has no email address to send the reminder to."),
                code="sales.reminder.no_email",
            )
        message = ReminderMessage(
            invoice=locked,
            contact=locked.contact,
            template=planned.template,
            language=planned.language,
            context=reminder_context(
                locked,
                planned.offset_days,
                amount_due=planned.found.amount_due,
                link=view_link(locked),
                language=planned.language,
            ),
        )
        result = reminder_channel("email").send(message)
        log = ReminderLog(
            organisation=locked.organisation,
            invoice=locked,
            step=None,
            contact=locked.contact,
            offset_days=planned.offset_days,
            channel="email",
            template=planned.template,
            scheduled_for=_local_today(locked),
            status=ReminderLogStatus.SENT if result.status == "sent" else ReminderLogStatus.SKIPPED,
            reason=result.reason if result.status != "sent" else "",
            number=planned.found.number,
            amount_due=planned.found.amount_due,
            recipients=list(result.recipients),
            message_ids=list(result.message_ids),
        )
        log.save()
        return log
