"""The Schedule 8 export (I-03-T22): the CCA schedule in the K-01 report engine,
``cca_schedule`` (``/o/<org>/reports/cca-schedule``), so its PDF and XLSX are the engine's
exports (``reports.exports``: same rows and order, totals as formulas in the XLSX) of the same
pools the screen shows (``cca_claims.schedule_pools``) — export totals = screen totals.

Parameter: ``tax_year`` (the calendar year the tax year ends in; default: the organisation's
current calendar year, the year the schedule screen opens on). One row per CCA class
(labelled "Class 8 — description (20 %)"), columns as Schedule 8: opening UCC, additions,
dispositions, half-year / AII adjustment, UCC before CCA, maximum CCA, CCA claimed, closing UCC,
recapture, terminal loss; the total row. Tax book only, by definition (no ``book`` parameter).
Gated by ``tax.cca.read``; the person needs ``tax.cca.view``.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext_lazy as _

from numo9.reports.engine import Column, ParamSpec, ReportDefinition, ReportRow, register

from .cca_models import CCAPool

ZERO = Decimal("0.00")
#: The Schedule 8 columns: (key, pool attribute or property).
FIELDS: tuple[str, ...] = (
    "opening_ucc",
    "additions",
    "dispositions",
    "adjustments",
    "ucc_before_cca",
    "max_cca",
    "claim",
    "closing_ucc",
    "recapture",
    "terminal_loss",
)


def class_label(pool: CCAPool, day: Any) -> str:
    from .models import class_on

    found = class_on(pool.class_no, day)
    label = str(_("Class %(class_no)s") % {"class_no": pool.class_no})
    if found is None:
        return label
    if found.rate is None:
        return f"{label} — {found.description}"
    return f"{label} — {found.description} ({Decimal(found.rate):.2f} %)"


def this_year(organisation: Any) -> int:
    from django.utils import timezone

    from numo9.orgsettings.locks import local_date

    return local_date(organisation, timezone.now()).year


@register
class CCAScheduleReport(ReportDefinition):
    id = "cca_schedule"
    slug = "cca-schedule"
    name = _("CCA schedule (Schedule 8)")
    description = _(
        "Undepreciated capital cost, maximum CCA and the CCA claimed by class for a tax year, in "
        "the tax book."
    )
    category = "tax"
    feature = "tax.cca.read"
    permission = "tax.cca.view"
    keywords = (_("capital cost allowance"), _("UCC"), _("Schedule 8"), _("CCA"))
    params = (ParamSpec("tax_year", "int"),)

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [
            Column("opening_ucc", str(_("Opening UCC"))),
            Column("additions", str(_("Additions"))),
            Column("dispositions", str(_("Dispositions"))),
            Column("adjustments", str(_("Half-year / AII adjustment"))),
            Column("ucc_before_cca", str(_("UCC before CCA"))),
            Column("max_cca", str(_("Maximum CCA"))),
            Column("claim", str(_("CCA claimed"))),
            Column("closing_ucc", str(_("Closing UCC"))),
            Column("recapture", str(_("Recapture"))),
            Column("terminal_loss", str(_("Terminal loss"))),
        ]

    def query(self, organisation: Any, params: dict[str, Any]) -> Any:
        from numo9.reports.engine import ReportError

        from .cca_claims import schedule_pools, year_dates

        year = int(params.get("tax_year") or this_year(organisation))
        if not 1900 <= year <= 2999:
            raise ReportError("tax_year is out of range.", code="reports.param.invalid")
        start, end = year_dates(organisation, year)
        return {"pools": schedule_pools(organisation, year), "end": end, "start": start}

    def rows(self, data: Any, params: dict[str, Any]) -> list[ReportRow]:
        return [
            ReportRow(
                key=f"class:{pool.class_no}",
                label=class_label(pool, data["end"]),
                values=[Decimal(getattr(pool, name)) for name in FIELDS],
            )
            for pool in data["pools"]
        ]

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        width = len(FIELDS)
        sums = [sum((row.values[i] or ZERO for row in rows), ZERO) for i in range(width)]
        return [ReportRow(key="total", label=str(_("Total")), kind="total", values=list(sums))]
