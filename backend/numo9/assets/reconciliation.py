"""Register ↔ general ledger reconciliation by asset type (I-01-T13).

The register ties to the GL every time it is opened (gap #34: Xero's register isn't linked to the
chart). ``reconcile(organisation, as_of)`` compares, for each asset type at ``as_of``:

- **cost** — the register: the cost of the **registered** (and disposed) assets of the type
  bought (purchase date, else in-service date) on or before ``as_of``, less what the registered
  cost sources take out (``register_cost_source``: I-05's disposals dated on or before
  ``as_of``); the GL: the accounting-book balance (debit
  − credit) of the type's cost account;
- **accumulated amortization** — the register: the assets' opening accumulated amortization
  plus what the registered accumulated sources add (``register_accumulated_source``: I-02's
  posted depreciation runs add their charges; I-05's disposals their catch-up less the
  accumulated amortization they removed); the GL: the credit balance of the type's
  accumulated amortization account.

Each row has both differences (register − GL) and, when a difference isn't zero, the
**offending journal lines**: posted lines of the account dated on or before ``as_of`` whose
journal isn't explained by the register — not the journal of a registered asset's bill (its
``source_bill_line``) or source journal, nor a journal an accumulated source explains — newest
first, at most ``MAX_LINES`` (with ``more`` when there are others).

Several types may share an account (two types on 6500 is normal; on one cost account it is
rare): a row then shows the account's GL balance against the register amounts of every type on
it (``shared``), and the totals count each account once. ``Reconciliation.difference`` is the
total cost difference plus the total accumulated difference: 0.00 means the register ties to
the GL ("Register 48,200.00 · GL 48,200.00 · Difference 0.00").
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db.models import Count, Q, Sum

from numo9.tenancy.context import org_context

from .models import AssetStatus, AssetType, FixedAsset

ZERO = Decimal("0.00")
MAX_LINES = 50

#: ``fn(organisation, as_of) -> ({asset_type_id: accumulated}, {explained journal entry ids})``.
AccumulatedSource = Callable[[Any, dt.date], tuple[dict[int, Decimal], set[int]]]
ACCUMULATED_SOURCES: list[AccumulatedSource] = []


#: ``fn(organisation, as_of) -> {asset_type_id: cost change}`` (I-05 disposals: negative).
CostSource = Callable[[Any, dt.date], dict[int, Decimal]]
COST_SOURCES: list[CostSource] = []


def register_cost_source(source: CostSource) -> None:
    """Add what changes the register's cost after purchase (I-05's disposals)."""
    if source not in COST_SOURCES:
        COST_SOURCES.append(source)


def register_accumulated_source(source: AccumulatedSource) -> None:
    """Add what posts accumulated amortization for registered assets (I-02's runs)."""
    if source not in ACCUMULATED_SOURCES:
        ACCUMULATED_SOURCES.append(source)


@dataclass(frozen=True)
class OffendingLine:
    entry_id: str
    entry_number: int | None
    date: dt.date | None
    line_id: int
    account_code: str
    debit: Decimal
    credit: Decimal
    description: str
    source_type: str


@dataclass(frozen=True)
class TypeRow:
    asset_type_id: int
    asset_type_ref: str
    asset_type: str
    cost_account: str
    accum_account: str
    assets: int
    register_cost: Decimal
    gl_cost: Decimal
    register_accum: Decimal
    gl_accum: Decimal
    shared: bool = False
    offending: tuple[OffendingLine, ...] = ()
    more: bool = False

    @property
    def cost_difference(self) -> Decimal:
        return self.register_cost - self.gl_cost

    @property
    def accum_difference(self) -> Decimal:
        return self.register_accum - self.gl_accum

    @property
    def balanced(self) -> bool:
        return self.cost_difference == 0 and self.accum_difference == 0


@dataclass(frozen=True)
class Reconciliation:
    as_of: dt.date
    rows: tuple[TypeRow, ...]
    register_cost: Decimal = ZERO
    gl_cost: Decimal = ZERO
    register_accum: Decimal = ZERO
    gl_accum: Decimal = ZERO

    @property
    def difference(self) -> Decimal:
        return (self.register_cost - self.gl_cost) + (self.register_accum - self.gl_accum)

    @property
    def balanced(self) -> bool:
        return self.difference == 0 and all(row.balanced for row in self.rows)


def _in_register(as_of: dt.date) -> Any:
    return FixedAsset.objects.filter(
        deleted_at__isnull=True, status__in=(AssetStatus.REGISTERED, AssetStatus.DISPOSED)
    ).filter(
        Q(purchase_date__lte=as_of)
        | Q(purchase_date__isnull=True, in_service_date__lte=as_of)
        | Q(purchase_date__isnull=True, in_service_date__isnull=True)
    )


def _explained_entries(assets: Any) -> set[int]:
    """Journals the registered assets came from: their bills' journals and source journals."""
    explained = set(
        assets.filter(source_entry__isnull=False).values_list("source_entry_id", flat=True)
    )
    explained |= {
        pk
        for pk in assets.filter(source_bill_line__isnull=False).values_list(
            "source_bill_line__document__journal_entry_id", flat=True
        )
        if pk is not None
    }
    return explained


def _offending(
    account_id: int, as_of: dt.date, explained: set[int]
) -> tuple[tuple[OffendingLine, ...], bool]:
    from numo9.ledger.balances import posted_lines

    rows = (
        posted_lines("accounting", date_to=as_of, accounts=[account_id])
        .exclude(entry_id__in=explained)
        .select_related("entry", "account")
        .order_by("-date", "-id")
    )
    found = list(rows[: MAX_LINES + 1])
    lines = tuple(
        OffendingLine(
            entry_id=str(line.entry.public_id),
            entry_number=line.entry.number,
            date=line.date,
            line_id=line.id,
            account_code=line.account.code,
            debit=line.debit,
            credit=line.credit,
            description=line.description or line.entry.narration,
            source_type=line.entry.source_type,
        )
        for line in found[:MAX_LINES]
    )
    return lines, len(found) > MAX_LINES


def reconcile(organisation: Any, as_of: dt.date, *, with_lines: bool = True) -> Reconciliation:
    """The register against the GL at ``as_of`` (module docstring)."""
    from numo9.ledger.balances import balances

    with org_context(organisation):
        types = list(
            AssetType.objects.filter(deleted_at__isnull=True)
            .select_related("cost_account", "accum_dep_account")
            .order_by("name")
        )
        assets = _in_register(as_of)
        per_type = {
            row["asset_type_id"]: row
            for row in assets.values("asset_type_id").annotate(
                cost=Sum("cost"),
                opening=Sum("opening_accum_dep"),
                count=Count("pk", filter=Q(status=AssetStatus.REGISTERED)),
            )
        }
        accumulated: dict[int, Decimal] = defaultdict(lambda: ZERO)
        cost_change: dict[int, Decimal] = defaultdict(lambda: ZERO)
        for cost_source in COST_SOURCES:
            for type_id, amount in cost_source(organisation, as_of).items():
                cost_change[type_id] += amount
        explained = _explained_entries(assets)
        for source in ACCUMULATED_SOURCES:
            amounts, entries = source(organisation, as_of)
            for type_id, amount in amounts.items():
                accumulated[type_id] += amount
            explained |= entries
        accounts = {t.cost_account_id for t in types} | {t.accum_dep_account_id for t in types}
        gl = balances("accounting", as_of=as_of, accounts=accounts)

        def register_cost(type_id: int) -> Decimal:
            return Decimal(per_type.get(type_id, {}).get("cost") or ZERO) + cost_change[type_id]

        def register_accum(type_id: int) -> Decimal:
            opening = Decimal(per_type.get(type_id, {}).get("opening") or ZERO)
            return opening + accumulated[type_id]

        on_cost: dict[int, list[AssetType]] = defaultdict(list)
        on_accum: dict[int, list[AssetType]] = defaultdict(list)
        for kind in types:
            on_cost[kind.cost_account_id].append(kind)
            on_accum[kind.accum_dep_account_id].append(kind)

        rows = []
        for kind in types:
            cost_mates, accum_mates = (
                on_cost[kind.cost_account_id],
                on_accum[kind.accum_dep_account_id],
            )
            row_cost = sum((register_cost(t.pk) for t in cost_mates), ZERO)
            row_accum = sum((register_accum(t.pk) for t in accum_mates), ZERO)
            gl_cost = gl.get(kind.cost_account_id, ZERO)
            gl_accum = -gl.get(kind.accum_dep_account_id, ZERO)
            offending: list[OffendingLine] = []
            more = False
            if with_lines:
                if row_cost != gl_cost:
                    lines, extra = _offending(kind.cost_account_id, as_of, explained)
                    offending.extend(lines)
                    more = more or extra
                if row_accum != gl_accum:
                    lines, extra = _offending(kind.accum_dep_account_id, as_of, explained)
                    offending.extend(lines)
                    more = more or extra
            rows.append(
                TypeRow(
                    asset_type_id=kind.pk,
                    asset_type_ref=str(kind.public_id),
                    asset_type=kind.name,
                    cost_account=str(kind.cost_account),
                    accum_account=str(kind.accum_dep_account),
                    assets=int(per_type.get(kind.pk, {}).get("count") or 0),
                    register_cost=row_cost,
                    gl_cost=gl_cost,
                    register_accum=row_accum,
                    gl_accum=gl_accum,
                    shared=len(cost_mates) > 1 or len(accum_mates) > 1,
                    offending=tuple(offending),
                    more=more,
                )
            )
        cost_accounts = set(on_cost)
        accum_accounts = set(on_accum)
        return Reconciliation(
            as_of=as_of,
            rows=tuple(rows),
            register_cost=sum((register_cost(t.pk) for t in types), ZERO),
            gl_cost=_total(gl, cost_accounts),
            register_accum=sum((register_accum(t.pk) for t in types), ZERO),
            gl_accum=-_total(gl, accum_accounts),
        )


def _total(gl: dict[int, Decimal], accounts: Iterable[int]) -> Decimal:
    return sum((gl.get(pk, ZERO) for pk in accounts), ZERO)


def reconciliation_json(result: Reconciliation) -> dict[str, Any]:
    """The API's shape (amounts as strings with two decimals)."""

    def money(value: Decimal) -> str:
        return f"{value:.2f}"

    return {
        "as_of": result.as_of.isoformat(),
        "balanced": result.balanced,
        "register_cost": money(result.register_cost),
        "gl_cost": money(result.gl_cost),
        "register_accum": money(result.register_accum),
        "gl_accum": money(result.gl_accum),
        "register_nbv": money(result.register_cost - result.register_accum),
        "gl_nbv": money(result.gl_cost - result.gl_accum),
        "difference": money(result.difference),
        "rows": [
            {
                "asset_type_id": row.asset_type_ref,
                "asset_type": row.asset_type,
                "cost_account": row.cost_account,
                "accum_account": row.accum_account,
                "assets": row.assets,
                "register_cost": money(row.register_cost),
                "gl_cost": money(row.gl_cost),
                "cost_difference": money(row.cost_difference),
                "register_accum": money(row.register_accum),
                "gl_accum": money(row.gl_accum),
                "accum_difference": money(row.accum_difference),
                "balanced": row.balanced,
                "shared": row.shared,
                "offending": [
                    {
                        "entry": line.entry_id,
                        "entry_number": line.entry_number,
                        "date": line.date.isoformat() if line.date else None,
                        "line_id": line.line_id,
                        "account": line.account_code,
                        "debit": money(line.debit),
                        "credit": money(line.credit),
                        "description": line.description,
                        "source_type": line.source_type,
                    }
                    for line in row.offending
                ],
                "more": row.more,
            }
            for row in result.rows
        ],
    }
