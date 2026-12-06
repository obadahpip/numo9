"""Year-end due-date reminders and the e-file notice (N-08-T22).

**Due date** — the last day of February after the tax year, moved to the next business day after
a weekend (``models.due_date``: 2026 slips → Monday 1 March 2027).

**Who is reminded** — an organisation **has year-end slips to issue** for tax year *Y* when it has
a slip year *Y* that isn't generated yet, or posted payroll (a pay run with its journal) paid in *Y*
and no generated slip year. Its owners, admins and payroll members get the event
``payroll.yearend_due`` (category Reminders, in-app + email per their preferences, EN / FR texts)
**30, 14, 7 and 1 days** before the due date and ``payroll.yearend_overdue`` once the date has
passed — each milestone **once** (``YearendReminder``, unique per organisation, tax year and
milestone), only the latest milestone reached (a job that didn't run for a week doesn't send three),
none once the XML is generated. The text says how many slips are prepared and recalls that more
than five slips of a type must be filed over the Internet.

**The job** ``numo9.yearend.daily`` (``tasks.py``, Celery beat daily) runs on each organisation's
local date from 1 January to the end of March of *Y + 1*.

**E-file notice** — ``efile_required(count)``: more than 5 slips of a type must be filed over the
Internet (CRA rule); Numo9 prepares and validates the XML, the client uploads it with Internet File
Transfer — Numo9 never files. The hub shows it per slip type (``efile`` in the overview).

**Calendar** — the K-05 / V-04 deadlines widget gets the year-end deadline through
``register_provider("payroll_yearend", …)`` (wired in ``YearendConfig.ready``).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text
from numo9.tenancy.context import org_context

from .models import ReportType, Slip, SlipType, SlipYear, SlipYearStatus, YearendReminder, due_date

MILESTONES: tuple[int, ...] = YearendReminder.MILESTONES
EFILE_THRESHOLD = 5
DUE_EVENT = "payroll.yearend_due"
OVERDUE_EVENT = "payroll.yearend_overdue"
JOB = "numo9.yearend.daily"
RECIPIENT_ROLES: tuple[str, ...] = ("owner", "admin", "payroll")
DEADLINE_TYPE = "payroll_yearend"
DUE_SOON_DAYS = 14
FILED = frozenset({SlipYearStatus.GENERATED, SlipYearStatus.AMENDED})

register_event(DUE_EVENT, NotificationCategory.REMINDERS, title_key="notifications.yearend.due")
register_event(
    OVERDUE_EVENT, NotificationCategory.REMINDERS, title_key="notifications.yearend.overdue"
)
register_text(
    "notifications.yearend.due",
    gettext_lazy("Year-end slips for %(year)s are due in %(days)s days"),
    gettext_lazy(
        "The T4, T4A and T5 slips and Summaries for %(year)s are due on %(due_date)s "
        "(%(slips)s slips prepared so far). Review the slips in Numo9, generate the XML returns, "
        "then upload them to the CRA — more than 5 slips of a type must be filed over the Internet."
    ),
)
register_text(
    "notifications.yearend.overdue",
    gettext_lazy("Year-end slips for %(year)s are overdue"),
    gettext_lazy(
        "The slips and Summaries for %(year)s were due on %(due_date)s. The CRA charges a "
        "penalty for late slips: generate the XML returns in Numo9 and upload them as soon as "
        "possible (%(slips)s slips prepared so far)."
    ),
)


def efile_required(count: int) -> bool:
    """More than 5 slips of one type: the CRA requires Internet filing."""
    return count > EFILE_THRESHOLD


def slip_counts(slip_year: SlipYear | None) -> dict[str, int]:
    counts = dict.fromkeys(SlipType.values, 0)
    if slip_year is None:
        return counts
    rows = (
        Slip.objects.filter(slip_year=slip_year, is_current=True, deleted_at__isnull=True)
        .exclude(report_type=ReportType.CANCELLED)
        .values_list("slip_type", flat=True)
    )
    for slip_type in rows:
        counts[slip_type] += 1
    return counts


def has_slips_to_issue(organisation: Any, tax_year: int) -> bool:
    from numo9.payroll.models import PayRun

    with org_context(organisation):
        slip_year = SlipYear.objects.filter(tax_year=tax_year, deleted_at__isnull=True).first()
        if slip_year is not None:
            return slip_year.status not in FILED
        return PayRun.objects.filter(
            deleted_at__isnull=True,
            journal__isnull=False,
            pay_date__gte=dt.date(tax_year, 1, 1),
            pay_date__lte=dt.date(tax_year, 12, 31),
        ).exists()


def due_milestone(tax_year: int, today: dt.date) -> int | None:
    """The reminder due on ``today``: 30 / 14 / 7 / 1 days before (the latest reached), 0 once
    overdue; None before the first milestone."""
    left = (due_date(tax_year) - today).days
    if left < 0:
        return 0
    for milestone in (1, 7, 14, 30):
        if left <= milestone:
            return milestone
    return None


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


def link(organisation: Any) -> str:
    return f"/o/{organisation.public_id}/payroll/year-end"


def send_reminder(organisation: Any, tax_year: int, milestone: int) -> bool:
    """Send a milestone's reminder once; False when it was already sent."""
    from numo9.notifications.services import notify

    try:
        with transaction.atomic(), org_context(organisation):
            row = YearendReminder.objects.create(
                organisation=organisation, tax_year=tax_year, milestone=milestone
            )
            slip_year = SlipYear.objects.filter(tax_year=tax_year, deleted_at__isnull=True).first()
            people = recipients(organisation)
            if people:
                notify(
                    OVERDUE_EVENT if milestone == 0 else DUE_EVENT,
                    people,
                    organisation=organisation,
                    params={
                        "year": tax_year,
                        "days": milestone,
                        "due_date": due_date(tax_year).isoformat(),
                        "slips": sum(slip_counts(slip_year).values()),
                    },
                    link=link(organisation),
                )
            row.recipients = len(people)
            row.save(update_fields=["recipients"])
    except IntegrityError:
        return False
    return True


def process(organisation: Any, now: Any = None) -> int | None:
    """The reminder due today for the organisation (sent once), or None."""
    from numo9.contacts.models import organisation_today

    today = organisation_today(organisation, now=now or timezone.now())
    if today.month > 3:
        return None
    tax_year = today.year - 1
    if not has_slips_to_issue(organisation, tax_year):
        return None
    milestone = due_milestone(tax_year, today)
    if milestone is None or not send_reminder(organisation, tax_year, milestone):
        return None
    return milestone


def run_daily(now: Any = None) -> dict[str, int]:
    """Every organisation with Payroll activity or a slip year (module docstring)."""
    from numo9.payroll.models import PayRun
    from numo9.tenancy.models import Organisation

    counts = {"checked": 0, **{f"reminder_{m}": 0 for m in MILESTONES}}
    ids = set(
        SlipYear._base_manager.filter(deleted_at__isnull=True).values_list(
            "organisation_id", flat=True
        )
    ) | set(
        PayRun._base_manager.filter(deleted_at__isnull=True, journal__isnull=False).values_list(
            "organisation_id", flat=True
        )
    )
    for organisation in Organisation.objects.filter(pk__in=ids).order_by("pk"):
        counts["checked"] += 1
        milestone = process(organisation, now)
        if milestone is not None:
            counts[f"reminder_{milestone}"] += 1
    return counts


def yearend_deadlines(organisation: Any, today: dt.date) -> list[Any]:
    """K-05 / V-04 deadlines provider: the slips' due date of last tax year while not generated."""
    from numo9.dashboard.deadlines import Deadline

    tax_year = today.year - 1
    if today > due_date(tax_year) + dt.timedelta(days=60):
        return []
    if not has_slips_to_issue(organisation, tax_year):
        return []
    due = due_date(tax_year)
    left = (due - today).days
    state = "overdue" if left < 0 else ("due_soon" if left <= DUE_SOON_DAYS else "upcoming")
    return [
        Deadline(
            kind=DEADLINE_TYPE,
            label=_("Year-end slips %(year)s (T4, T4A, T5)") % {"year": tax_year},
            period_start=dt.date(tax_year, 1, 1),
            period_end=dt.date(tax_year, 12, 31),
            due_date=due,
            payment_due_date=None,
            status=state,
            href=link(organisation),
        )
    ]
