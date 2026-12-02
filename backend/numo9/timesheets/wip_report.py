"""Unbilled work in progress (J-03-T09) in the K-01 report engine.

``unbilled-wip`` (``/o/<org>/reports/unbilled-wip``): what can still be invoiced — approved
billable time and billable expenses on no invoice (``numo9.timesheets.billing``: the same items
the invoice's picker offers) — grouped by **project** (default) or **customer**: the unbilled
hours (decimal, 7:30 → 7.50), the time's value (hours × rate), the expenses at cost (no mark-up:
it is chosen when invoicing) and the total.

Parameters: ``date_to`` (items dated up to this day; empty: all), ``group_by`` (``project`` or
``customer``), ``project`` (a code), ``customer`` (a name, contains) and ``currency`` (the
expenses of one currency; the organisation's base currency by default — time is always in the
base currency, so it shows only with the base currency).

Data validation: every row is the sum of its items and the total row is the sum of every item of
the selection (``Σ rows = Σ unbilled items``), rounded once.

Gated by ``accounting.project_time.read``; the person needs ``accounting.time.view``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.utils.translation import gettext_lazy as _

from numo9.reports.engine import Column, ParamSpec, ReportDefinition, ReportRow, register

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
GROUPS = ("project", "customer")


@dataclass
class WipRow(ReportRow):
    """A row keeping its exact sums: the total adds those, so it equals the items."""

    minutes: int = 0
    time: Decimal = ZERO
    expenses: Decimal = ZERO


def _hours(minutes: int) -> Decimal:
    return (Decimal(minutes) / Decimal(60)).quantize(CENT, ROUND_HALF_UP)


def _money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, ROUND_HALF_UP)


@register
class UnbilledWipReport(ReportDefinition):
    id = "unbilled-wip"
    slug = "unbilled-wip"
    name = _("Unbilled work in progress")
    description = _(
        "Approved billable time and billable expenses not invoiced yet, by project or customer."
    )
    category = "projects"
    feature = "accounting.project_time.read"
    permission = "accounting.time.view"
    keywords = (
        _("WIP"),
        _("unbilled"),
        _("billable time"),
        _("work in progress"),
        "travaux en cours",
    )
    params = (
        ParamSpec("date_to", "date"),
        ParamSpec("group_by", "choice", "project", GROUPS),
        ParamSpec("project", "text"),
        ParamSpec("customer", "text"),
        ParamSpec("currency", "text"),
    )

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [
            Column("hours", str(_("Hours"))),
            Column("time", str(_("Time"))),
            Column("expenses", str(_("Expenses"))),
            Column("total", str(_("Total unbilled"))),
        ]

    def query(self, organisation: Any, params: dict[str, Any]) -> Any:
        from numo9.currencies.rates import base_currency

        from .billing import (
            bill_item,
            claim_item,
            time_item,
            unbilled_bill_lines,
            unbilled_claim_lines,
            unbilled_time,
        )

        base = base_currency(organisation)
        currency = (str(params.get("currency") or "").strip().upper()) or base
        until = params.get("date_to")
        items = []
        if currency == base:
            items += [time_item(entry, base) for entry in unbilled_time(until=until)]
        items += [bill_item(line) for line in unbilled_bill_lines(until=until)]
        items += [claim_item(line) for line in unbilled_claim_lines(until=until)]
        items = [item for item in items if item.currency == currency]
        if params.get("project"):
            code = str(params["project"]).strip().lower()
            items = [item for item in items if item.project.code.lower() == code]
        customers = self._customers(items)
        if params.get("customer"):
            text = str(params["customer"]).strip().lower()
            items = [item for item in items if text in customers.get(item.customer_id, "").lower()]
        return {"items": items, "customers": customers}

    @staticmethod
    def _customers(items: list[Any]) -> dict[int | None, str]:
        from numo9.contacts.models import Contact

        ids = {item.customer_id for item in items if item.customer_id}
        rows = Contact.objects.filter(pk__in=ids).values_list("pk", "display_name")
        names: dict[int | None, str] = dict(rows)
        names[None] = str(_("No customer"))
        return names

    def rows(self, data: Any, params: dict[str, Any]) -> list[ReportRow]:
        group_by = params.get("group_by") or "project"
        customers: dict[int | None, str] = data["customers"]
        sums: dict[str, dict[str, Any]] = {}
        for item in data["items"]:
            if group_by == "customer":
                key = f"customer:{item.customer_id or 0}"
                label = customers.get(item.customer_id, customers[None])
            else:
                key = f"project:{item.project.code}"
                label = f"{item.project.code} · {item.project.name}"
            bucket = sums.setdefault(
                key,
                {"label": label, "minutes": 0, "time": ZERO, "expenses": ZERO},
            )
            if item.is_time:
                bucket["minutes"] += item.minutes
                bucket["time"] += item.cost
            else:
                bucket["expenses"] += item.cost
        return [
            self._row(key, str(b["label"]), "row", b["minutes"], b["time"], b["expenses"])
            for key, b in sorted(sums.items(), key=lambda pair: str(pair[1]["label"]).lower())
        ]

    @staticmethod
    def _row(
        key: str,
        label: str,
        kind: str,
        minutes: int,
        time: Decimal,
        expenses: Decimal,
    ) -> WipRow:
        return WipRow(
            key=key,
            label=label,
            kind=kind,
            values=[_hours(minutes), _money(time), _money(expenses), _money(time + expenses)],
            minutes=minutes,
            time=time,
            expenses=expenses,
        )

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        """The exact sums of every row's items, rounded once (Σ rows = Σ unbilled items)."""
        wip = [r for r in rows if isinstance(r, WipRow)]
        return [
            self._row(
                "total",
                str(_("Total")),
                "total",
                sum(r.minutes for r in wip),
                sum((r.time for r in wip), ZERO),
                sum((r.expenses for r in wip), ZERO),
            )
        ]
