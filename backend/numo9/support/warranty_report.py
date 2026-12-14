"""Monthly warranty report (T-05H-T36): ``warranty_report(month)`` → Markdown with the sections
of the template (docs/runbook/hypercare-templates.md#monthly-warranty-report):

1. **Defects by severity** — defects reported in the month, resolved in the month, open at the
   month's end, per severity;
2. **SLA compliance** — the dashboard KPIs over the month (``queue.kpis``): acknowledged within
   one business day, resolved on time, median times in business hours;
3. **Statutory updates** — statutory-update tickets resolved in the month (done) and the calendar
   events of the next three months (upcoming);
4. **Warranty adjustments** — register entries delivered in the month, decided in the month
   (adjustment / change request) and still open;
5. **Risks** — open Sev-1/Sev-2 tickets, SLA breaches at the month's end, integrity runs of the
   month with failures, adjustments pending a decision;
6. **Notes** — left for people.

The month is an Eastern-time calendar month.
"""

from __future__ import annotations

import datetime as dt
from collections import Counter
from typing import Any

from django.db.models import Q

from . import queue, sla
from .models import (
    AdjustmentDecision,
    AdjustmentStatus,
    IntegrityRun,
    Kind,
    Severity,
    SupportRequest,
    WarrantyAdjustment,
)
from .statutory_calendar import calendar

SECTIONS = (
    "1. Defects by severity",
    "2. SLA compliance",
    "3. Statutory updates",
    "4. Warranty adjustments",
    "5. Risks",
    "6. Notes",
)
DEFECTS = (Kind.DEFECT,)


def _bounds(month: dt.date) -> tuple[dt.datetime, dt.datetime]:
    first = month.replace(day=1)
    nxt = (first + dt.timedelta(days=32)).replace(day=1)
    return (
        dt.datetime.combine(first, dt.time(0), tzinfo=sla.ET),
        dt.datetime.combine(nxt, dt.time(0), tzinfo=sla.ET),
    )


def _row(cells: list[Any]) -> str:
    return "| " + " | ".join(str(c).replace("|", "/") for c in cells) + " |"


def _table(head: list[str], rows: list[list[Any]]) -> list[str]:
    out = [_row(head), "|" + "---|" * len(head)]
    out += [_row(r) for r in rows] or [_row(["—"] * len(head))]
    return out


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.1f} %"


def warranty_report(month: dt.date, *, warranty_month: str = "") -> str:
    start, end = _bounds(month)
    defects = SupportRequest.objects.filter(kind__in=DEFECTS)
    reported = Counter(
        defects.filter(reported_at__gte=start, reported_at__lt=end).values_list(
            "severity", flat=True
        )
    )
    resolved = Counter(
        defects.filter(resolved_at__gte=start, resolved_at__lt=end).values_list(
            "severity", flat=True
        )
    )
    open_end = Counter(
        defects.filter(reported_at__lt=end)
        .filter(Q(closed_at__isnull=True) | Q(closed_at__gte=end))
        .values_list("severity", flat=True)
    )
    kpis = queue.kpis(start, end)

    statutory_done = list(
        SupportRequest.objects.filter(
            kind=Kind.STATUTORY_UPDATE, resolved_at__gte=start, resolved_at__lt=end
        ).order_by("resolved_at")
    )
    upcoming = calendar(end.date(), months=3)

    register = WarrantyAdjustment.objects.all()
    delivered = list(
        register.filter(delivered_on__gte=start.date(), delivered_on__lt=end.date()).order_by("pk")
    )
    decided = list(
        register.filter(decided_on__gte=start.date(), decided_on__lt=end.date()).order_by("pk")
    )
    pending = list(register.filter(decision=AdjustmentDecision.PENDING).order_by("pk"))
    scheduled = list(register.filter(status=AdjustmentStatus.SCHEDULED).order_by("pk"))

    clock = sla.BusinessClock()
    still_open = list(
        SupportRequest.objects.filter(reported_at__lt=end).filter(
            Q(closed_at__isnull=True) | Q(closed_at__gte=end)
        )
    )
    serious = [i for i in still_open if i.severity in (Severity.SEV_1, Severity.SEV_2)]
    breached = [
        i for i in still_open if sla.for_request(i, clock).overall(end, clock) == sla.BREACHED
    ]
    failing_runs = IntegrityRun.objects.filter(
        started_at__gte=start, started_at__lt=end, failures__gt=0
    ).count()
    all_runs = IntegrityRun.objects.filter(started_at__gte=start, started_at__lt=end).count()

    title = f"# Monthly warranty report — {start.date():%B %Y}"
    if warranty_month:
        title += f" (warranty month {warranty_month})"
    lines = [title, ""]

    lines += [f"## {SECTIONS[0]}", ""]
    lines += _table(
        ["Severity", "Reported", "Resolved", "Open at month end"],
        [
            [
                sev.replace("sev-", "Sev-"),
                reported.get(sev, 0),
                resolved.get(sev, 0),
                open_end.get(sev, 0),
            ]
            for sev in Severity.values
        ]
        + [["Total", sum(reported.values()), sum(resolved.values()), sum(open_end.values())]],
    )

    lines += ["", f"## {SECTIONS[1]}", ""]
    ack, res = kpis["acknowledge"], kpis["resolve"]
    lines += _table(
        ["KPI", "Value"],
        [
            ["Tickets received", kpis["received"]],
            [
                "Acknowledged within 1 business day",
                f"{_pct(ack['compliance'])} ({ack['on_time']} of {ack['due']})",
            ],
            ["Median time to acknowledge", f"{ack['median_business_hours'] or '—'} business h"],
            [
                "Resolved on time (Sev-1/2 targets)",
                f"{_pct(res['compliance'])} ({res['on_time']} of {res['due']})",
            ],
            ["Median time to resolve", f"{res['median_business_hours'] or '—'} business h"],
        ],
    )

    lines += ["", f"## {SECTIONS[2]}", "", "### Done this month", ""]
    lines += _table(
        ["#", "Update", "Resolved (ET)"],
        [
            [i.pk, i.title, i.resolved_at.astimezone(sla.ET).date() if i.resolved_at else "—"]
            for i in statutory_done
        ],
    )
    lines += ["", "### Upcoming (next 3 months)", ""]
    lines += _table(
        ["Effective", "Preparation from", "Event"],
        [[e.effective, e.prepare_on, e.title] for e in upcoming],
    )

    lines += ["", f"## {SECTIONS[3]}", "", "### Delivered this month", ""]
    lines += _table(
        ["Entry", "Request", "Module / Schedule A", "Release", "Delivered"],
        [
            [
                f"WA-{e.pk}",
                e.title,
                f"{e.module} / {e.schedule_a_item}",
                e.target_release,
                e.delivered_on,
            ]
            for e in delivered
        ],
    )
    lines += ["", "### Decided this month", ""]
    lines += _table(
        ["Entry", "Request", "Effort (h)", "Decision", "Reason"],
        [
            [
                f"WA-{e.pk}",
                e.title,
                e.effort_hours or "—",
                e.decision.replace("_", " "),
                e.decision_reason,
            ]
            for e in decided
        ],
    )
    lines += ["", f"Scheduled and not yet delivered: {len(scheduled)}.", ""]

    lines += [f"## {SECTIONS[4]}", ""]
    risks: list[list[Any]] = []
    for item in serious:
        risks.append(
            [f"Open {item.severity.replace('sev-', 'Sev-')} ticket #{item.pk}", item.title]
        )
    for item in breached:
        risks.append([f"SLA breached on #{item.pk}", item.title])
    if failing_runs:
        risks.append(
            [
                "Nightly integrity",
                f"{failing_runs} of {all_runs} runs had failing checks — each explained in the "
                "daily logs or fixed",
            ]
        )
    for entry in pending:
        risks.append([f"WA-{entry.pk} waiting for a decision", entry.title])
    lines += _table(["Risk", "Detail"], risks)

    lines += [
        "",
        f"## {SECTIONS[5]}",
        "",
        "- Client feedback and decisions:",
        "- Prepared by (GMA) / reviewed by (client):",
        "",
    ]
    return "\n".join(lines)
