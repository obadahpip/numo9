"""Loaders — items with their opening stock, and fixed assets with their opening UCC by class
(T-01-T42), through the H-01 / H-04 and I-01 / I-03 services.

**Items** — every item decision (T-01-T22) is written by H-01's item import
(``items.importing.import_items``, applied: matched on the code so a re-import never duplicates,
non-destructive updates, tracked items without accounts get the organisation's) as one row per
item. A **tracked** item's opening stock — quantity on hand and total value at the conversion
date, as in Xero — is brought in by the H-04 movement service (``MovementService.record``): an
adjustment at the conversion date at Xero's unit cost, whose contra account is the item's own
inventory account, so it **posts nothing**: the GL inventory balance is already in the opening
balances (T-01-T33) and the stock now values to it (inventory valuation = GL inventory). A
service or untracked item never carries stock.

**Fixed assets** — every asset decision (T-01-T23: the accepted CCA class, cost, in-service
date, book method, opening accumulated depreciation) is written by I-01's fixed-asset import
(``assets.importing.import_assets``, applied: matched on the asset number) — each asset under an
asset type of its accounts (the organisation's, else one made from the decision's accounts and
class). Nothing posts: the cost and the accumulated depreciation are in the opening balances.
The **opening UCC by class** (the decisions' UCC, added per class) is entered for the tax year
of the conversion date with I-03's ``enter_opening`` (never replaced by a roll-forward). The
register cost per account is compared with the chart (``totals.register_differences``).
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from numo9.imports.parser import Row, Sheet
from numo9.imports.report import Action
from numo9.ledger.models import Account
from numo9.ledger.renumber import acting_as

from ..dryrun import LoaderReport
from ..models import DecisionKind, ExportType, ImportBatch
from . import common
from .common import ZERO, LoadError, SourceRow

ITEM_COLUMNS = (
    "code",
    "name",
    "description",
    "type",
    "sales_price",
    "purchase_price",
    "sales_account",
    "purchase_account",
    "inventory_account",
    "cogs_account",
    "is_sold",
    "is_purchased",
    "status",
)
ASSET_COLUMNS = (
    "number",
    "name",
    "asset_type",
    "purchase_date",
    "in_service_date",
    "cost",
    "book_method",
    "book_rate",
    "useful_life_months",
    "cca_class",
    "opening_accum_dep",
    "status",
)
ACTIONS = {Action.CREATE: "create", Action.UPDATE: "update", Action.UNCHANGED: "skip"}


def _sheet(name: str, columns: tuple[str, ...], rows: list[dict[str, str]]) -> Sheet:
    return Sheet(
        name,
        columns,
        1,
        tuple(
            Row(n + 2, tuple(str(r.get(c, "") or "") for c in columns)) for n, r in enumerate(rows)
        ),
    )


def _decided(
    batch: ImportBatch, kind: str, export_type: str, key: str
) -> list[tuple[SourceRow, dict[str, Any]]]:
    decisions = common.decisions(batch, kind)
    found = []
    for row in common.rows(batch, export_type):
        chosen = common.answer_of(decisions.get(row.text(key)))
        if chosen:
            found.append((row, chosen))
    return found


# ---- items (H-01) and opening stock (H-04) ------------------------------------------------------


def _item_cells(chosen: dict[str, Any]) -> dict[str, str]:
    return {
        "code": str(chosen.get("code") or ""),
        "name": str(chosen.get("name") or chosen.get("code") or ""),
        "description": str(chosen.get("sales_description") or ""),
        "type": "tracked"
        if chosen.get("tracked")
        else "service"
        if not chosen.get("purchase_price")
        else "untracked",
        "sales_price": str(chosen.get("sales_price") or ""),
        "purchase_price": str(chosen.get("purchase_price") or ""),
        "sales_account": str(chosen.get("sales_account") or ""),
        "purchase_account": ""
        if chosen.get("tracked")
        else str(chosen.get("purchase_account") or ""),
        "inventory_account": str(chosen.get("inventory_account") or "")
        if chosen.get("tracked")
        else "",
        "cogs_account": str(chosen.get("cogs_account") or "") if chosen.get("tracked") else "",
        "is_sold": "yes" if chosen.get("sales_account") or chosen.get("sales_price") else "",
        "is_purchased": "yes" if chosen.get("purchase_price") or chosen.get("tracked") else "",
        "status": "archived" if chosen.get("status") == "archived" else "active",
    }


def _opening_stock(batch: ImportBatch, item: Any, chosen: dict[str, Any], person: Any) -> bool:
    """The tracked item's stock at the conversion date (posts nothing); False when it has none
    or already has it."""
    from numo9.inventory.accounts import inventory_account
    from numo9.inventory.locations import default_location
    from numo9.inventory.models import MovementType, StockMovement
    from numo9.inventory.movements import MovementLine, MovementService

    quantity = Decimal(str(chosen.get("opening_quantity") or "0"))
    value = Decimal(str(chosen.get("opening_value") or "0"))
    if not chosen.get("tracked") or quantity <= ZERO:
        return False
    source_id = f"{batch.public_id}:{item.code}"
    if StockMovement.objects.filter(source_type=OPENING_SOURCE, source_id=source_id).exists():
        return False
    account = inventory_account(item)
    MovementService.record(
        [
            MovementLine(
                item,
                default_location(batch.organisation),
                quantity,
                MovementType.ADJUSTMENT,
                unit_cost=(value / quantity).quantize(Decimal("0.000001")),
                total=value,
                contra_account=account,  # its own inventory account: no journal
                description=_("Opening stock from Xero"),
            )
        ],
        date=batch.conversion_date,
        source_type=OPENING_SOURCE,
        source_id=source_id,
        narration=_("Opening stock from Xero"),
        user=person,
    )
    return True


OPENING_SOURCE = "xero_import.opening_stock"


def run_items(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
    from numo9.items.importing import import_items
    from numo9.items.models import Item

    report = LoaderReport("items")
    person = common.person(batch, context)
    for file_name, row_no, reason in common.rejected_rows(batch, ExportType.ITEMS):
        report.reject(file_name, row_no, reason)
    decided = _decided(batch, DecisionKind.ITEM, ExportType.ITEMS, "code")
    if not decided:
        return report
    sheet = _sheet("xero-items", ITEM_COLUMNS, [_item_cells(c) for _r, c in decided])
    with acting_as(person), common.attributed(batch, None, step="items"):
        done = import_items(
            sheet, {c: c for c in ITEM_COLUMNS}, apply=True, actor=person, filename="items"
        )
    stock = ZERO
    for (source, chosen), result in zip(decided, done.rows, strict=True):
        if result.action == Action.ERROR:
            report.reject(source.file, source.row, "; ".join(e.message for e in result.errors))
            continue
        item = Item.objects.filter(code__iexact=str(chosen.get("code"))).first()
        if item is None:
            report.reject(source.file, source.row, _("The item wasn't saved."))
            continue
        common.link(batch, item, "item", str(chosen.get("code")))
        common.written(batch, source, item)

        def opening(item: Any = item, chosen: dict[str, Any] = chosen) -> str:
            return "update" if _opening_stock(batch, item, chosen, person) else "skip"

        action = ACTIONS.get(result.action, "skip")
        report.add(action)
        if common.each(batch, LoaderReport("stock"), source, opening) == "update":
            stock += Decimal(str(chosen.get("opening_value") or "0"))
    report.totals = {"opening_stock_value": format(stock, "f")}
    return report


# ---- fixed assets (I-01) and opening UCC (I-03) -------------------------------------------------


def _asset_type(batch: ImportBatch, chosen: dict[str, Any]) -> str:
    from numo9.assets.creation import type_for_account
    from numo9.assets.models import AssetType

    cost = Account.objects.filter(code=str(chosen.get("asset_account") or "")).first()
    if cost is None:
        raise LoadError(
            _("The asset's account %(code)s isn't in the imported chart of accounts.")
            % {"code": chosen.get("asset_account") or "—"}
        )
    found = type_for_account(cost)
    if found is not None:
        return str(found.name)
    accumulated = Account.objects.filter(code=str(chosen.get("accumulated_account") or "")).first()
    expense = Account.objects.filter(code=str(chosen.get("expense_account") or "")).first()
    method = str(chosen.get("method") or "") or "db"
    rate = Decimal(str(chosen.get("rate") or "0")) if method == "db" else None
    life = str(chosen.get("life_years") or "")
    made = AssetType(
        organisation=batch.organisation,
        name=cost.name[:120],
        cost_account=cost,
        accum_dep_account=accumulated,
        dep_expense_account=expense,
        default_book_method=method,
        default_book_rate=rate or (Decimal("20") if method == "db" else None),
        default_useful_life_months=int(Decimal(life) * 12) if method == "sl" and life else None,
        default_cca_class_no=str(chosen.get("cca_class") or ""),
    )
    made.full_clean(exclude=["organisation"])
    made.save()
    return str(made.name)


def _asset_cells(batch: ImportBatch, chosen: dict[str, Any]) -> dict[str, str]:
    method = str(chosen.get("method") or "")
    life = str(chosen.get("life_years") or "")
    return {
        "number": str(chosen.get("number") or ""),
        "name": str(chosen.get("name") or ""),
        "asset_type": _asset_type(batch, chosen),
        "purchase_date": str(chosen.get("in_service") or ""),
        "in_service_date": str(chosen.get("in_service") or ""),
        "cost": str(chosen.get("cost") or ""),
        "book_method": method,
        "book_rate": str(chosen.get("rate") or "") if method == "db" else "",
        "useful_life_months": str(int(Decimal(life) * 12)) if method == "sl" and life else "",
        "cca_class": str(chosen.get("cca_class") or ""),
        "opening_accum_dep": str(chosen.get("accumulated") or ""),
        "status": "draft" if chosen.get("status") == "draft" else "registered",
    }


def run_assets(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
    from numo9.assets.cca_claims import enter_opening
    from numo9.assets.disposals import tax_year_of
    from numo9.assets.importing import import_assets
    from numo9.assets.models import FixedAsset

    report = LoaderReport("fixed_assets")
    person = common.person(batch, context)
    for file_name, row_no, reason in common.rejected_rows(batch, ExportType.FIXED_ASSETS):
        report.reject(file_name, row_no, reason)
    decided = []
    for source, chosen in _decided(batch, DecisionKind.ASSET, ExportType.FIXED_ASSETS, "number"):
        if chosen.get("status") == "disposed":
            report.add("skip")  # disposed before the conversion: not in the register
            continue
        try:
            with acting_as(person), common.attributed(batch, source):
                decided.append((source, chosen, _asset_cells(batch, chosen)))
        except (LoadError, ValidationError) as error:
            report.reject(source.file, source.row, common.reason_of(error))
    if not decided:
        return report
    sheet = _sheet("xero-fixed-assets", ASSET_COLUMNS, [cells for _s, _c, cells in decided])
    with acting_as(person), common.attributed(batch, None, step="fixed_assets"):
        done = import_assets(
            sheet, {c: c for c in ASSET_COLUMNS}, apply=True, actor=person, filename="fixed assets"
        )
    ucc: dict[str, Decimal] = defaultdict(lambda: ZERO)
    register: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for (source, chosen, _cells), result in zip(decided, done.rows, strict=True):
        if result.action == Action.ERROR:
            report.reject(source.file, source.row, "; ".join(e.message for e in result.errors))
            continue
        report.add(ACTIONS.get(result.action, "skip"))
        asset = FixedAsset.objects.filter(number__iexact=str(chosen.get("number"))).first()
        if asset is not None:
            common.link(batch, asset, "asset", str(chosen.get("number")))
            common.written(batch, source, asset)
        if chosen.get("cca_class"):
            ucc[str(chosen["cca_class"])] += Decimal(str(chosen.get("ucc_opening") or "0"))
        register[str(chosen.get("asset_account") or "")] += Decimal(str(chosen.get("cost") or "0"))
    year = tax_year_of(batch.organisation, batch.conversion_date)
    for class_no, amount in sorted(ucc.items()):
        with acting_as(person), common.attributed(batch, None, cca_class=class_no):
            enter_opening(batch.organisation, year, class_no, amount)
    report.totals = {
        "ucc_by_class": {k: format(v, "f") for k, v in sorted(ucc.items())},  # type: ignore[dict-item]
        "register_cost": {k: format(v, "f") for k, v in sorted(register.items())},  # type: ignore[dict-item]
        "register_differences": batch.stats.get("register_differences", []),
        "tax_year": str(year),
    }
    return report
