"""The disposal schedule (I-05-T11): asset disposals in the K-01 report engine, ``asset_disposals``
(``/o/<org>/reports/asset-disposals``), in the **accounting book**, the **tax book** or **side by
side** (K-07: Accounting · Adjustments · Tax per column, so each disposal's book-tax difference is
on its row) — PDF and XLSX are the engine's exports of the same rows.

Parameters: ``date_from`` / ``date_to`` (both required: the disposals dated in the period),
``book`` (``accounting`` — the default —, ``tax`` or ``side_by_side``). One row per **posted**
disposal (a reversed one is left out: its journal and the reversal net to zero), labelled "FA-0001
Desk — 20 Nov 2026 · Sale · Class 8", in date order; the total row. The columns mean the same
thing in each book:

=================  ==================================  ===========================================
column             accounting book                     tax book
=================  ==================================  ===========================================
proceeds           proceeds                            proceeds
cost               cost removed                        capital cost of the part disposed
written_off        accumulated amortization removed    capital cost above the disposition
                   (catch-up included)                 (accumulated CCA given up)
carrying           net book value                      disposition (lesser of proceeds and capital
                                                       cost: what leaves the class's UCC)
gain               gain (loss) on disposal             capital gain
=================  ==================================  ===========================================

**Ties to the GL** (``tie_out``): for each book, the totals are compared with the ledger lines of
the disposal journals (source ``assets.disposal``, the reversals copied with it) dated in the
period, in that book — proceeds with the clearing account's debits, cost with the asset types'
cost accounts' credits, the gain with the gain / loss account's credits; written off with the
accumulated amortization (net of the catch-up) or accumulated CCA debits. A difference is a
``warning`` alert naming the column and both amounts. (In the tax book a class with a cost
limit — Class 10.1 — shows its capital cost, below the book cost the GL removes: the warning
names that difference.)

Gated by ``accounting.fixed_assets.read``; the person needs ``assets.view``.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext_lazy as _

from numo9.reports.engine import Column, ParamSpec, ReportDefinition, ReportRow, register

from .disposal_models import AssetDisposal, DisposalStatus

ZERO = Decimal("0.00")
COLUMNS = ("proceeds", "cost", "written_off", "carrying", "gain")
BOOKS = ("accounting", "tax", "side_by_side")


def figures(row: AssetDisposal, book: str) -> list[Decimal]:
    """The row's values in ``book`` (module docstring)."""
    if book == "tax":
        return [
            Decimal(row.proceeds),
            Decimal(row.capital_cost),
            Decimal(row.capital_cost) - Decimal(row.tax_disposition),
            Decimal(row.tax_disposition),
            Decimal(row.capital_gain),
        ]
    return [
        Decimal(row.proceeds),
        Decimal(row.cost_disposed),
        Decimal(row.accum_disposed),
        Decimal(row.nbv_disposed),
        Decimal(row.gain_loss),
    ]


def posted_disposals(
    organisation: Any, date_from: dt.date, date_to: dt.date
) -> list[AssetDisposal]:
    from numo9.tenancy.context import org_context

    with org_context(organisation):
        return list(
            AssetDisposal.objects.filter(
                status=DisposalStatus.POSTED,
                disposal_date__gte=date_from,
                disposal_date__lte=date_to,
            )
            .select_related("asset", "asset_type")
            .order_by("disposal_date", "created_at", "pk")
        )


def tie_out(
    organisation: Any, date_from: dt.date, date_to: dt.date, book: str
) -> dict[str, Decimal]:
    """The GL's figures of the disposal journals in the period, per column (module docstring)."""
    from django.db.models import F, Sum
    from django.db.models.functions import Coalesce

    from numo9.ledger.balances import posted_lines
    from numo9.ledger.models import Account, SystemRole
    from numo9.tenancy.context import org_context

    from .disposals import SOURCE_TYPE
    from .models import AssetType

    with org_context(organisation):
        types = AssetType._base_manager.filter(organisation=organisation)
        cost_accounts = set(types.values_list("cost_account_id", flat=True))
        accum_accounts = set(types.values_list("accum_dep_account_id", flat=True))
        roles = dict(
            Account._base_manager.filter(
                organisation=organisation,
                system_role__in=(
                    SystemRole.DISPOSAL_CLEARING,
                    SystemRole.DISPOSAL_GAIN_LOSS,
                    SystemRole.ACCUMULATED_CCA,
                ),
            ).values_list("system_role", "pk")
        )
        lines = posted_lines(
            book, date_from=date_from, date_to=date_to, organisation=organisation
        ).filter(entry__source_type=SOURCE_TYPE)

        def net(accounts: set[int], credit: bool) -> Decimal:
            expression = F("credit") - F("debit") if credit else F("debit") - F("credit")
            found = lines.filter(account_id__in=accounts).aggregate(
                total=Coalesce(Sum(expression), ZERO)
            )["total"]
            return Decimal(found).quantize(Decimal("0.01"))

        clearing = (
            {roles[SystemRole.DISPOSAL_CLEARING]}
            if SystemRole.DISPOSAL_CLEARING in roles
            else set()
        )
        gain = (
            {roles[SystemRole.DISPOSAL_GAIN_LOSS]}
            if SystemRole.DISPOSAL_GAIN_LOSS in roles
            else set()
        )
        cca = {roles[SystemRole.ACCUMULATED_CCA]} if SystemRole.ACCUMULATED_CCA in roles else set()
        proceeds = net(clearing, credit=False)
        cost = net(cost_accounts, credit=True)
        if book == "tax":
            written_off = net(cca, credit=False)
            capital_gain = net(gain, credit=True)
            return {
                "proceeds": proceeds,
                "cost": cost,
                "written_off": written_off,
                "carrying": cost - written_off,
                "gain": capital_gain,
            }
        # Accounting: the accumulated amortization lines net the catch-up credits with the
        # removal debits; the disposals' catch-ups are added back to compare the removal.
        catch_up = (
            AssetDisposal.objects.filter(
                status=DisposalStatus.POSTED,
                disposal_date__gte=date_from,
                disposal_date__lte=date_to,
            ).aggregate(total=Coalesce(Sum("catch_up"), ZERO))["total"]
            or ZERO
        )
        removed = net(accum_accounts, credit=False) + Decimal(catch_up)
        return {
            "proceeds": proceeds,
            "cost": cost,
            "written_off": removed,
            "carrying": cost - removed,
            "gain": net(gain, credit=True),
        }


@register
class AssetDisposalsReport(ReportDefinition):
    id = "asset_disposals"
    slug = "asset-disposals"
    name = _("Asset disposals")
    description = _(
        "Disposals of fixed assets in a period: proceeds, cost, accumulated amortization, net "
        "book value and gain or loss — or the tax book's disposition and capital gain."
    )
    category = "financial"
    feature = "accounting.fixed_assets.read"
    permission = "assets.view"
    keywords = (_("disposal schedule"), _("gain on disposal"), _("asset sales"))
    side_by_side = True
    params = (
        ParamSpec("date_from", "date", required=True),
        ParamSpec("date_to", "date", required=True),
        ParamSpec("book", "choice", "accounting", BOOKS),
    )

    def columns(self, params: dict[str, Any]) -> list[Column]:
        if params.get("book") == "tax":
            return [
                Column("proceeds", str(_("Proceeds"))),
                Column("cost", str(_("Capital cost"))),
                Column("written_off", str(_("Capital cost above the disposition"))),
                Column("carrying", str(_("Disposition (UCC reduction)"))),
                Column("gain", str(_("Capital gain"))),
            ]
        return [
            Column("proceeds", str(_("Proceeds"))),
            Column("cost", str(_("Cost removed"))),
            Column("written_off", str(_("Accumulated amortization removed"))),
            Column("carrying", str(_("Net book value"))),
            Column("gain", str(_("Gain (loss)"))),
        ]

    def query(self, organisation: Any, params: dict[str, Any]) -> list[AssetDisposal]:
        from numo9.reports.engine import ReportError

        if params["date_to"] < params["date_from"]:
            raise ReportError("date_to is before date_from.", code="reports.param.invalid")
        return posted_disposals(organisation, params["date_from"], params["date_to"])

    def rows(self, data: list[AssetDisposal], params: dict[str, Any]) -> list[ReportRow]:
        book = "tax" if params.get("book") == "tax" else "accounting"
        return [
            ReportRow(
                key=f"disposal:{row.public_id}",
                label=str(
                    _("%(asset)s — %(date)s · %(kind)s · Class %(class_no)s")
                    % {
                        "asset": f"{row.asset.number} {row.asset.name}",
                        "date": row.disposal_date.isoformat(),
                        "kind": row.get_kind_display(),
                        "class_no": row.cca_class_no,
                    }
                ),
                values=list(figures(row, book)),
            )
            for row in data
        ]

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        sums = [sum((row.values[i] or ZERO for row in rows), ZERO) for i in range(len(COLUMNS))]
        return [ReportRow(key="total", label=str(_("Total")), kind="total", values=list(sums))]

    def alerts(self, organisation: Any, result: Any) -> list[dict[str, Any]]:
        """A warning per column whose total differs from the GL's disposal journals."""
        book = "tax" if result.params.get("book") == "tax" else "accounting"
        gl = tie_out(organisation, result.params["date_from"], result.params["date_to"], book)
        total = result.totals[0].values
        alerts = []
        for index, key in enumerate(COLUMNS):
            if total[index] != gl[key]:
                alerts.append(
                    {
                        "code": "assets.disposals.gl_difference",
                        "level": "warning",
                        "message": str(
                            _("%(column)s: the disposals total %(report)s, the GL %(gl)s.")
                            % {
                                "column": result.columns[index].label,
                                "report": f"{total[index]:.2f}",
                                "gl": f"{gl[key]:.2f}",
                            }
                        ),
                    }
                )
        return alerts
