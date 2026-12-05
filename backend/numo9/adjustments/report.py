"""The adjusted trial balance as a report of the engine (K-10-T08): its export.

``AdjustedTrialBalanceReport`` (id ``adjusted_trial_balance``, slug ``adjusted-trial-balance``)
runs ``adjusted_trial_balance`` (K-10-T03) for ``date_from`` … ``date_to`` (default: this
financial year) in the accounting or tax book, with the ten columns of the screen — Opening,
Debits, Credits, Closing, Adjustments, Adjusted, each as debit / credit — one row per account in
code order and a Total row (each column the sum of the rows). Being a registered report it gets,
with nothing more:

- ``GET reports/adjusted-trial-balance/export?file=pdf|xlsx|csv`` — the PDF working paper
  (Letter, 1 in margins, the organisation's names), the XLSX (amounts as numbers, the totals as
  ``=SUM(…)`` formulas) and the CSV: the screen's rows and totals, never a second computation
  (K-01-T10);
- a place in the report catalogue and the global search, gated by ``accounting.reports.read``.

The screen itself (``/o/<org>/reports/adjusted-trial-balance``) is K-10-T07's, fed by
``GET reports/adjusted-tb``; both read the same query, so export totals = screen totals. Draft
adjustments change without a posting, so runs are never cached.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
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

from .adjusted_tb import AdjustedTrialBalance, adjusted_trial_balance

ZERO = Decimal("0.00")
COLUMNS = (
    ("opening_debit", _("Opening debit")),
    ("opening_credit", _("Opening credit")),
    ("movement_debit", _("Debits")),
    ("movement_credit", _("Credits")),
    ("closing_debit", _("Closing debit")),
    ("closing_credit", _("Closing credit")),
    ("adjustment_debit", _("Adjustments debit")),
    ("adjustment_credit", _("Adjustments credit")),
    ("adjusted_debit", _("Adjusted debit")),
    ("adjusted_credit", _("Adjusted credit")),
)


@register
class AdjustedTrialBalanceReport(ReportDefinition):
    id = "adjusted_trial_balance"
    slug = "adjusted-trial-balance"
    name = _("Adjusted trial balance")
    description = _(
        "The trial balance with proposed adjustments (AJE-1, AJE-2 …) and the adjusted balances."
    )
    category = "financial"
    keywords = (_("AJE"), _("adjusting entries"), _("working trial balance"), "balance ajustée")
    params = (
        ParamSpec("date_from", "date"),
        ParamSpec("date_to", "date"),
        ParamSpec("book", "choice", "accounting", ("accounting", "tax")),
    )

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [Column(key, str(label)) for key, label in COLUMNS]

    def clean_params(self, raw: Any) -> dict[str, Any]:
        """The schema's cleaning, then the period: an empty date is this financial year's (the
        active organisation's), so the header, the run and the file name all name the period."""
        params = super().clean_params(raw)
        if params.get("date_from") is None or params.get("date_to") is None:
            from django.utils import timezone

            from numo9.tenancy.context import current_org

            from .api import default_period

            organisation = current_org()
            if organisation is not None:
                first, last = default_period(organisation, timezone.localdate())
                params["date_from"] = params.get("date_from") or first
                params["date_to"] = params.get("date_to") or last
        if (
            params.get("date_from")
            and params.get("date_to")
            and params["date_from"] > params["date_to"]
        ):
            raise ReportError(
                "date_from must be on or before date_to.", code="reports.param.invalid"
            )
        return params

    def query(self, organisation: Any, params: dict[str, Any]) -> AdjustedTrialBalance:
        start, end = params.get("date_from"), params.get("date_to")
        if start is None or end is None:  # run outside a request: the organisation's own year
            from django.utils import timezone

            from .api import default_period

            first, last = default_period(organisation, timezone.localdate())
            start, end = start or first, end or last
            params["date_from"], params["date_to"] = start, end
        return adjusted_trial_balance(params["book"], start, end, organisation=organisation)

    def rows(self, data: AdjustedTrialBalance, params: dict[str, Any]) -> list[ReportRow]:
        return [
            ReportRow(
                key=f"account:{row.code}",
                label=f"{row.code} · {row.name}",
                values=[value or None for value in row.values()],
                drill={
                    "account": row.code,
                    "book": data.book,
                    "from": data.date_from,
                    "to": data.date_to,
                },
            )
            for row in data.rows
        ]

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        sums = [sum((r.values[i] or ZERO for r in rows), ZERO) for i in range(len(COLUMNS))]
        return [ReportRow("total", str(_("Total")), "total", list(sums))]
