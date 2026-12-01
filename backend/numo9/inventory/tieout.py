"""Inventory tie-out (H-04-T17): the GL Inventory balance of each inventory account against the
valuation of the stock that posts to it.

``tieout(organisation, as_of=None)`` → one ``AccountTieout`` per inventory account (every
Inventory-type account with a balance, and every account items post their stock to): the
**GL** balance (debit − credit of posted lines in the accounting book, dated up to ``as_of``) and
the **valuation** (Σ total cost of the stock movements up to ``as_of`` of the items whose
inventory account it is — the item's own, else the organisation's default, H-04-T05), with the
difference. Every movement with value posts its journal in the same transaction, so the
difference is zero unless the books were changed around the stock (a manual journal to an
inventory account, a movement whose journal was reversed by hand…).

Used by ``manage.py tieout_inventory`` (the release gate, like ``tieout_books``) and by the
exceptions-engine rule ``INVENTORY_GL_MISMATCH`` (K-09 registry, ``numo9.inventory.rules``).

``stocklevel_tieout(organisation)`` (H-03-T13) checks the other cache: per item × location, the
cached ``StockLevel.qty_on_hand`` against Σ movement ``base_qty`` — used by
``manage.py tieout_stocklevels``.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db.models import Sum

from numo9.tenancy.context import org_context

from .models import StockMovement

ZERO = Decimal("0.00")


@dataclass(frozen=True)
class AccountTieout:
    account: Any
    gl: Decimal
    valuation: Decimal

    @property
    def difference(self) -> Decimal:
        return self.gl - self.valuation


def _default_inventory(organisation: Any) -> Any:
    from numo9.items.provisioning import find_inventory

    return find_inventory(organisation)


def tieout(organisation: Any, as_of: dt.date | None = None) -> list[AccountTieout]:
    from numo9.items.models import Item
    from numo9.ledger import balances
    from numo9.ledger.models import Account, AccountSubtype, Book

    with org_context(organisation):
        movements = StockMovement._base_manager.filter(organisation_id=organisation.pk)
        if as_of is not None:
            movements = movements.filter(date__lte=as_of)
        by_item = {
            int(row["item_id"]): Decimal(row["value"] or 0)
            for row in movements.values("item_id").annotate(value=Sum("total_cost")).order_by()
        }
        default = _default_inventory(organisation)
        valuation: dict[int, Decimal] = {}
        for item_id, account_id in Item._base_manager.filter(pk__in=list(by_item)).values_list(
            "pk", "inventory_account_id"
        ):
            target = account_id or (default.pk if default is not None else 0)
            valuation[target] = valuation.get(target, ZERO) + by_item[item_id]
        inventory_accounts = list(
            Account._base_manager.filter(
                organisation_id=organisation.pk, subtype=AccountSubtype.INVENTORY
            ).values_list("pk", flat=True)
        )
        ids = sorted({*inventory_accounts, *(k for k in valuation if k)})
        gl = balances.balances(
            Book.ACCOUNTING, as_of=as_of, accounts=ids, organisation=organisation
        )
        rows: list[AccountTieout] = []
        accounts = {a.pk: a for a in Account._base_manager.filter(pk__in=ids)}
        for pk in ids:
            balance, value = Decimal(gl.get(pk, ZERO)), valuation.get(pk, ZERO)
            if balance == 0 and value == 0:
                continue
            rows.append(AccountTieout(accounts[pk], balance, value))
        if valuation.get(0):  # stock without any inventory account (no chart): all difference
            rows.append(AccountTieout(None, ZERO, valuation[0]))
        return rows


def differences(organisation: Any, as_of: dt.date | None = None) -> list[AccountTieout]:
    return [row for row in tieout(organisation, as_of) if row.difference != 0]


# --- Stock levels vs movements (H-03-T13) ---------------------------------------------------


@dataclass(frozen=True)
class StockLevelTieout:
    """One item × location: the cached ``StockLevel.qty_on_hand`` against Σ movement ``base_qty``.

    ``level`` is ``None`` when movements exist but no ``StockLevel`` row does (the cache lost a
    row); ``movements`` is zero for a level row nothing ever moved into.
    """

    item_id: int
    location_id: int
    level: Decimal | None
    movements: Decimal

    @property
    def cached(self) -> Decimal:
        return self.level if self.level is not None else Decimal(0)

    @property
    def difference(self) -> Decimal:
        return self.cached - self.movements


def stocklevel_tieout(organisation: Any) -> list[StockLevelTieout]:
    """Every item × location of ``organisation`` with a stock level or a movement: the cached
    quantity on hand against the sum of its movements (H-03 rule: on hand = Σ movements). The
    cache is kept in the movement's transaction under a row lock (H-03-T05), so every difference
    means the cache was changed outside ``StockLevelService`` (a raw update, a restore…)."""
    from .models import StockLevel

    with org_context(organisation):
        sums: dict[tuple[int, int], Decimal] = {
            (int(r["item_id"]), int(r["location_id"])): Decimal(r["qty"] or 0)
            for r in StockMovement._base_manager.filter(organisation_id=organisation.pk)
            .values("item_id", "location_id")
            .annotate(qty=Sum("base_qty"))
            .order_by()
        }
        levels: dict[tuple[int, int], Decimal] = {
            (int(item), int(location)): Decimal(qty)
            for item, location, qty in StockLevel._base_manager.filter(
                organisation_id=organisation.pk
            ).values_list("item_id", "location_id", "qty_on_hand")
        }
    keys = sorted({*sums, *levels})
    return [
        StockLevelTieout(i, loc, levels.get((i, loc)), sums.get((i, loc), ZERO)) for i, loc in keys
    ]


def stocklevel_differences(organisation: Any) -> list[StockLevelTieout]:
    """The item × location pairs whose cached on hand differs from Σ movements (a missing level
    row with non-zero movements counts)."""
    return [row for row in stocklevel_tieout(organisation) if row.difference != 0]
