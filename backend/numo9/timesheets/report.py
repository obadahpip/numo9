"""Timesheet report (J-02-T12) in the K-01 report engine.

``timesheet`` (``/o/<org>/reports/timesheet``): hours of a period grouped by **person**,
**project** or **billable** (``group_by``), with the billable and non-billable hours, the billable
value (hours × rate of the billable time) and the cost (hours × cost rate). Hours are decimal hours
to two places (7:30 → 7.50).

Parameters: ``date_from`` / ``date_to`` (required), ``group_by`` (``person`` — the default —,
``project`` or ``billable``), ``status`` (``recorded`` — approved and billed time, the default:
what the project P&L counts —, ``submitted``, ``draft``, ``rejected`` or ``all`` but running
timers), ``project`` (a code) and ``person`` (a name or email, contains).

Data validation: every row is the sum of its entries, and the total row is the sum of every entry
of the selection (``Σ rows = Σ entries`` — the same minutes the timesheet list totals).

Gated by ``accounting.project_time.read``; the person needs ``accounting.time.view``.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.utils.translation import gettext_lazy as _

from numo9.reports.engine import (
    Column,
    ParamSpec,
    ReportDefinition,
    ReportError,
    ReportRow,
    register,
)

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
GROUPS = ("person", "project", "billable")
STATUSES = ("recorded", "submitted", "draft", "rejected", "all")


@dataclass
class TimeRow(ReportRow):
    """A report row that keeps its exact sums: the total row adds those (not the rounded hours),
    so the total equals the entries."""

    minutes: int = 0
    billable_minutes: int = 0
    value: Decimal = ZERO
    cost: Decimal = ZERO


def hours(minutes: int) -> Decimal:
    return (Decimal(minutes) / Decimal(60)).quantize(CENT, ROUND_HALF_UP)


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, ROUND_HALF_UP)


@register
class TimesheetReport(ReportDefinition):
    id = "timesheet"
    slug = "timesheet"
    name = _("Timesheet summary")
    description = _(
        "Hours by person, project or billable, with the billable value and the cost of the time."
    )
    category = "projects"
    feature = "accounting.project_time.read"
    permission = "accounting.time.view"
    keywords = (
        _("timesheets"),
        _("hours"),
        _("billable hours"),
        _("utilisation"),
        "feuilles de temps",
    )
    params = (
        ParamSpec("date_from", "date", required=True),
        ParamSpec("date_to", "date", required=True),
        ParamSpec("group_by", "choice", "person", GROUPS),
        ParamSpec("status", "choice", "recorded", STATUSES),
        ParamSpec("project", "text"),
        ParamSpec("person", "text"),
    )

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [
            Column("hours", str(_("Hours"))),
            Column("billable_hours", str(_("Billable hours"))),
            Column("non_billable_hours", str(_("Non-billable hours"))),
            Column("billable_value", str(_("Billable value"))),
            Column("cost", str(_("Cost"))),
        ]

    def query(self, organisation: Any, params: dict[str, Any]) -> Any:
        from django.db.models import Q

        from .models import RECORDED_STATUSES, TimeEntry

        start: dt.date = params["date_from"]
        end: dt.date = params["date_to"]
        if end < start:
            raise ReportError("date_to is before date_from.", code="reports.param.invalid")
        rows = TimeEntry.objects.filter(
            deleted_at__isnull=True,
            minutes__isnull=False,
            timer_started_at__isnull=True,
            date__gte=start,
            date__lte=end,
        )
        status = params.get("status") or "recorded"
        if status == "recorded":
            rows = rows.filter(status__in=RECORDED_STATUSES)
        elif status != "all":
            rows = rows.filter(status=status)
        if params.get("project"):
            rows = rows.filter(project__code__iexact=str(params["project"]).strip())
        if params.get("person"):
            text = str(params["person"]).strip()
            rows = rows.filter(Q(user__name__icontains=text) | Q(user__email__icontains=text))
        return list(
            rows.select_related("user", "project").values_list(
                "user__public_id",
                "user__name",
                "user__email",
                "project__code",
                "project__name",
                "billable",
                "minutes",
                "rate",
                "cost_rate",
            )
        )

    def _group(self, row: tuple[Any, ...], group_by: str) -> tuple[str, str]:
        person_id, name, email, code, project_name, billable = row[:6]
        if group_by == "project":
            return f"project:{code}", f"{code} · {project_name}"
        if group_by == "billable":
            return (
                ("billable:yes", str(_("Billable")))
                if billable
                else (
                    "billable:no",
                    str(_("Non-billable")),
                )
            )
        return f"person:{person_id}", name or email

    def rows(self, data: Any, params: dict[str, Any]) -> list[ReportRow]:
        group_by = params.get("group_by") or "person"
        sums: dict[str, dict[str, Any]] = {}
        for row in data:
            key, label = self._group(row, group_by)
            billable, minutes, rate, cost_rate = row[5], int(row[6]), row[7], row[8]
            bucket = sums.setdefault(
                key, {"label": label, "minutes": 0, "billable": 0, "value": ZERO, "cost": ZERO}
            )
            bucket["minutes"] += minutes
            if billable:
                bucket["billable"] += minutes
                if rate is not None:
                    bucket["value"] += Decimal(rate) * minutes / 60
            if cost_rate is not None:
                bucket["cost"] += Decimal(cost_rate) * minutes / 60
        out: list[ReportRow] = []
        for key, bucket in sorted(sums.items(), key=lambda item: str(item[1]["label"]).lower()):
            out.append(
                self._row(
                    key,
                    str(bucket["label"]),
                    "row",
                    bucket["minutes"],
                    bucket["billable"],
                    bucket["value"],
                    bucket["cost"],
                )
            )
        return out

    @staticmethod
    def _row(
        key: str, label: str, kind: str, minutes: int, billable: int, value: Decimal, cost: Decimal
    ) -> TimeRow:
        return TimeRow(
            key=key,
            label=label,
            kind=kind,
            values=[
                hours(minutes),
                hours(billable),
                hours(minutes - billable),
                money(value),
                money(cost),
            ],
            minutes=minutes,
            billable_minutes=billable,
            value=value,
            cost=cost,
        )

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        """The exact sums of every row's entries, rounded once (Σ rows = Σ entries)."""
        timed = [r for r in rows if isinstance(r, TimeRow)]
        return [
            self._row(
                "total",
                str(_("Total")),
                "total",
                sum(r.minutes for r in timed),
                sum(r.billable_minutes for r in timed),
                sum((r.value for r in timed), ZERO),
                sum((r.cost for r in timed), ZERO),
            )
        ]
