"""The continuity report in the K-01 report engine (I-02-T13): ``fixed_asset_continuity``
(``/o/<org>/reports/fixed-asset-continuity``), so its PDF and XLSX come from the engine's exports
(``reports.exports``: same rows, same order, totals as formulas in the XLSX) — the figures of the
continuity screen, which reads the same ``continuity.continuity()``.

Parameters: ``date_from`` and ``date_to`` (both required — the screen sends the dates it shows),
``by`` (``type``, the default, or ``asset``). Columns: opening cost, additions, disposals, closing
cost, opening accumulated, charge, disposals, closing accumulated, NBV; one row per asset type (or
per asset, labelled with its number, name and type) and the total row. A run whose closing
columns don't equal the GL carries a ``warning`` alert with both totals.

Gated by ``accounting.fixed_assets.read``; the person needs ``assets.view``.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext_lazy as _

from numo9.reports.engine import Column, ParamSpec, ReportDefinition, ReportRow, register

from .continuity import Continuity, Roll, continuity

GROUPS = ("type", "asset")
ZERO = Decimal("0.00")
#: Positions of the closing cost and closing accumulated columns.
CLOSING_COST, CLOSING_ACCUM = 3, 7


def values_of(roll: Roll) -> list[Decimal | None]:
    return [
        roll.opening_cost,
        roll.additions,
        roll.cost_disposals,
        roll.closing_cost,
        roll.opening_accum,
        roll.charge,
        roll.accum_disposals,
        roll.closing_accum,
        roll.nbv,
    ]


@register
class FixedAssetContinuityReport(ReportDefinition):
    id = "fixed_asset_continuity"
    slug = "fixed-asset-continuity"
    name = _("Fixed asset continuity")
    description = _(
        "Cost and accumulated amortization rolled forward by asset type or asset, tied to the GL."
    )
    category = "financial"
    feature = "accounting.fixed_assets.read"
    permission = "assets.view"
    keywords = (_("continuity schedule"), _("fixed asset roll-forward"), _("amortization"))
    params = (
        ParamSpec("date_from", "date", required=True),
        ParamSpec("date_to", "date", required=True),
        ParamSpec("by", "choice", "type", GROUPS),
    )

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [
            Column("opening_cost", str(_("Opening cost"))),
            Column("additions", str(_("Additions"))),
            Column("cost_disposals", str(_("Disposals (cost)"))),
            Column("closing_cost", str(_("Closing cost"))),
            Column("opening_accum", str(_("Opening accumulated amortization"))),
            Column("charge", str(_("Amortization"))),
            Column("accum_disposals", str(_("Disposals (accumulated)"))),
            Column("closing_accum", str(_("Closing accumulated amortization"))),
            Column("nbv", str(_("Net book value"))),
        ]

    def query(self, organisation: Any, params: dict[str, Any]) -> Continuity:
        from numo9.reports.engine import ReportError

        if params["date_to"] < params["date_from"]:
            raise ReportError("date_to is before date_from.", code="reports.param.invalid")
        return continuity(organisation, params["date_from"], params["date_to"])

    def rows(self, data: Continuity, params: dict[str, Any]) -> list[ReportRow]:
        if params.get("by") == "asset":
            return [
                ReportRow(
                    key=f"asset:{asset.public_id}",
                    label=f"{asset.number} {asset.name} — {row.name}",
                    values=values_of(asset.roll),
                )
                for row in data.rows
                for asset in row.assets
            ]
        return [
            ReportRow(key=f"type:{row.public_id}", label=row.name, values=values_of(row.roll))
            for row in data.rows
        ]

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        """Column by column, the sum of the rows (= the continuity total: every asset is in exactly
        one row)."""
        width = len(self.columns(params))
        sums = [sum((row.values[i] or ZERO for row in rows), ZERO) for i in range(width)]
        return [ReportRow(key="total", label=str(_("Total")), kind="total", values=list(sums))]

    def alerts(self, organisation: Any, result: Any) -> list[dict[str, Any]]:
        """A warning when the closing columns differ from the GL at ``date_to``."""
        from .reconciliation import reconcile

        gl = reconcile(organisation, result.params["date_to"], with_lines=False)
        total = result.totals[0].values
        closing_cost, closing_accum = total[CLOSING_COST], total[CLOSING_ACCUM]
        if closing_cost == gl.gl_cost and closing_accum == gl.gl_accum:
            return []
        return [
            {
                "code": "assets.continuity.gl_difference",
                "level": "warning",
                "message": str(
                    _(
                        "The closing columns differ from the GL: cost %(cost)s vs %(gl_cost)s, "
                        "accumulated amortization %(accum)s vs %(gl_accum)s."
                    )
                    % {
                        "cost": f"{closing_cost:.2f}",
                        "gl_cost": f"{gl.gl_cost:.2f}",
                        "accum": f"{closing_accum:.2f}",
                        "gl_accum": f"{gl.gl_accum:.2f}",
                    }
                ),
            }
        ]
