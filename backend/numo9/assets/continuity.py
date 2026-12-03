"""Fixed-asset continuity report (I-02-T10): cost and accumulated amortization rolled forward from
``date_from`` to ``date_to``, by asset type and by asset — and tied to the GL.

For each **registered** or **disposed** asset (drafts aren't in the books), with I-05's posted
disposals (``disposals.continuity_moves``) on their dates:

- **cost** — *opening*: the cost of an asset bought (purchase date, else in-service date — the
  register ↔ GL rule of I-01-T13) before ``date_from``, less the cost disposed of before then;
  *additions*: bought from ``date_from`` to ``date_to``; *disposals*: the cost removed by
  disposals in the period; *closing* = opening + additions − disposals;
- **accumulated amortization** — *opening*: the opening accumulated amortization brought in at
  conversion (I-01-T08) plus the asset's lines of **posted** runs whose period end is before
  ``date_from`` and the catch-up of earlier disposals, less the accumulated amortization they
  removed; *charge*: lines of posted runs with a period end from ``date_from`` to ``date_to`` plus
  the catch-up amortization of disposals in the period; *disposals*: the accumulated amortization
  they removed; *closing* = opening + charge − disposals. A rolled-back run (or reversed
  disposal) is left out: its journal and the reversal are both in the GL and net to zero. An asset
  disposed of entirely before the period has no row;
- **NBV** = closing cost − closing accumulated.

Rows by asset type (with their assets) and totals. **Closing = GL**: the closing columns are
compared with the GL balances (accounting book) of each type's cost and accumulated-amortization
accounts at ``date_to`` through the register ↔ GL reconciliation (``reconciliation.reconcile``,
which shares accounts between types the same way); ``ties`` is true when every difference is 0.00.
The runs feed that reconciliation as its accumulated source (``run_accumulated``, registered in
``AssetsConfig.ready``): the posted runs' charges by type, and their journals (and reversals) as
explained entries.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db.models import Q, Sum

from numo9.tenancy.context import org_context

from .models import AssetStatus, AssetType, FixedAsset
from .run_models import DepreciationLine, DepreciationRun, RunStatus

ZERO = Decimal("0.00")


def run_accumulated(organisation: Any, as_of: dt.date) -> tuple[dict[int, Decimal], set[int]]:
    """The reconciliation's accumulated source (I-01-T13): posted runs' charges by asset type to
    ``as_of`` and every run journal (and reversal) dated on or before it."""
    with org_context(organisation):
        amounts = {
            row["asset_type_id"]: Decimal(row["total"] or ZERO)
            for row in DepreciationLine.objects.filter(
                run__status=RunStatus.POSTED, run__period_end__lte=as_of, deleted_at__isnull=True
            )
            .values("asset_type_id")
            .annotate(total=Sum("amount"))
        }
        entries: set[int] = set()
        for journal, reversal in DepreciationRun.objects.filter(
            period_end__lte=as_of, journal__isnull=False
        ).values_list("journal_id", "reversal_journal_id"):
            entries.add(journal)
            if reversal is not None:
                entries.add(reversal)
    return amounts, entries


@dataclass
class Roll:
    """One row of the report (an asset, an asset type or the total)."""

    opening_cost: Decimal = ZERO
    additions: Decimal = ZERO
    cost_disposals: Decimal = ZERO
    opening_accum: Decimal = ZERO
    charge: Decimal = ZERO
    accum_disposals: Decimal = ZERO

    @property
    def closing_cost(self) -> Decimal:
        return self.opening_cost + self.additions - self.cost_disposals

    @property
    def closing_accum(self) -> Decimal:
        return self.opening_accum + self.charge - self.accum_disposals

    @property
    def nbv(self) -> Decimal:
        return self.closing_cost - self.closing_accum

    def add(self, other: Roll) -> None:
        self.opening_cost += other.opening_cost
        self.additions += other.additions
        self.cost_disposals += other.cost_disposals
        self.opening_accum += other.opening_accum
        self.charge += other.charge
        self.accum_disposals += other.accum_disposals


@dataclass
class AssetRow:
    asset_id: int
    public_id: str
    number: str
    name: str
    roll: Roll


@dataclass
class TypeRow:
    asset_type_id: int
    public_id: str
    name: str
    cost_account: str
    accum_account: str
    roll: Roll = field(default_factory=Roll)
    assets: list[AssetRow] = field(default_factory=list)
    gl_cost: Decimal = ZERO
    gl_accum: Decimal = ZERO
    shared: bool = False

    @property
    def cost_difference(self) -> Decimal:
        return self.roll.closing_cost - self.gl_cost

    @property
    def accum_difference(self) -> Decimal:
        return self.roll.closing_accum - self.gl_accum


@dataclass
class Continuity:
    date_from: dt.date
    date_to: dt.date
    rows: list[TypeRow]
    total: Roll
    gl_cost: Decimal
    gl_accum: Decimal

    @property
    def ties(self) -> bool:
        return self.total.closing_cost == self.gl_cost and self.total.closing_accum == self.gl_accum


def default_from(organisation: Any, date_to: dt.date) -> dt.date:
    """The first day of the fiscal year of ``date_to``."""
    from numo9.ledger.period_close import fiscal_year_of

    return fiscal_year_of(organisation, date_to)[0]


def continuity(organisation: Any, date_from: dt.date, date_to: dt.date) -> Continuity:
    """The report (module docstring)."""
    from .reconciliation import reconcile

    if date_to < date_from:
        raise ValueError("date_to is before date_from")
    with org_context(organisation):
        assets = list(
            FixedAsset.objects.filter(
                deleted_at__isnull=True,
                status__in=(AssetStatus.REGISTERED, AssetStatus.DISPOSED),
            )
            .filter(
                Q(purchase_date__lte=date_to)
                | Q(purchase_date__isnull=True, in_service_date__lte=date_to)
            )
            .order_by("number", "pk")
        )
        charged: dict[int, tuple[Decimal, Decimal]] = defaultdict(lambda: (ZERO, ZERO))
        lines = (
            DepreciationLine.objects.filter(
                run__status=RunStatus.POSTED, run__period_end__lte=date_to, deleted_at__isnull=True
            )
            .values("asset_id")
            .annotate(
                before=Sum("amount", filter=Q(run__period_end__lt=date_from)),
                within=Sum("amount", filter=Q(run__period_end__gte=date_from)),
            )
        )
        for row in lines:
            charged[row["asset_id"]] = (row["before"] or ZERO, row["within"] or ZERO)
        from .disposals import Moves, continuity_moves

        disposed = continuity_moves(organisation, date_from, date_to)
        types = {
            t.pk: t
            for t in AssetType.objects.filter(deleted_at__isnull=True).select_related(
                "cost_account", "accum_dep_account"
            )
        }
    rows: dict[int, TypeRow] = {}
    for asset in assets:
        bought = asset.purchase_date or asset.in_service_date
        before, within = charged[asset.pk]
        cost = Decimal(asset.cost)
        moves = disposed.get(asset.pk, Moves())
        roll = Roll(
            opening_cost=(cost if bought is not None and bought < date_from else ZERO)
            - moves.cost_before,
            additions=cost if bought is not None and bought >= date_from else ZERO,
            cost_disposals=moves.cost_within,
            opening_accum=Decimal(asset.opening_accum_dep or 0)
            + before
            + moves.catch_up_before
            - moves.removed_before,
            charge=within + moves.catch_up_within,
            accum_disposals=moves.removed_within,
        )
        if asset.status == AssetStatus.DISPOSED and roll == Roll() and asset.pk in disposed:
            continue  # disposed of entirely before the period
        kind = types[asset.asset_type_id]
        row = rows.get(kind.pk)
        if row is None:
            row = rows[kind.pk] = TypeRow(
                asset_type_id=kind.pk,
                public_id=str(kind.public_id),
                name=kind.name,
                cost_account=str(kind.cost_account),
                accum_account=str(kind.accum_dep_account),
            )
        row.assets.append(AssetRow(asset.pk, str(asset.public_id), asset.number, asset.name, roll))
        row.roll.add(roll)
    gl = reconcile(organisation, date_to, with_lines=False)
    for recon in gl.rows:
        if recon.asset_type_id in rows:
            target = rows[recon.asset_type_id]
            target.gl_cost, target.gl_accum, target.shared = (
                recon.gl_cost,
                recon.gl_accum,
                recon.shared,
            )
    total = Roll()
    ordered = sorted(rows.values(), key=lambda r: r.name.lower())
    for row in ordered:
        total.add(row.roll)
    return Continuity(date_from, date_to, ordered, total, gl.gl_cost, gl.gl_accum)


def continuity_json(report: Continuity, *, with_assets: bool = True) -> dict[str, Any]:
    """The API's and the exports' shape (amounts as strings with two decimals)."""

    def money(value: Decimal) -> str:
        return f"{value:.2f}"

    def roll_json(roll: Roll) -> dict[str, str]:
        return {
            "opening_cost": money(roll.opening_cost),
            "additions": money(roll.additions),
            "cost_disposals": money(roll.cost_disposals),
            "closing_cost": money(roll.closing_cost),
            "opening_accum": money(roll.opening_accum),
            "charge": money(roll.charge),
            "accum_disposals": money(roll.accum_disposals),
            "closing_accum": money(roll.closing_accum),
            "nbv": money(roll.nbv),
        }

    return {
        "date_from": report.date_from.isoformat(),
        "date_to": report.date_to.isoformat(),
        "rows": [
            {
                "asset_type_id": row.public_id,
                "asset_type": row.name,
                "cost_account": row.cost_account,
                "accum_account": row.accum_account,
                "count": len(row.assets),
                **roll_json(row.roll),
                "gl_cost": money(row.gl_cost),
                "gl_accum": money(row.gl_accum),
                "shared": row.shared,
                "assets": [
                    {
                        "id": asset.public_id,
                        "number": asset.number,
                        "name": asset.name,
                        **roll_json(asset.roll),
                    }
                    for asset in row.assets
                ]
                if with_assets
                else [],
            }
            for row in report.rows
        ],
        "totals": roll_json(report.total),
        "gl_cost": money(report.gl_cost),
        "gl_accum": money(report.gl_accum),
        "ties": report.ties,
    }
