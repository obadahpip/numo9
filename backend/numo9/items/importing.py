"""Item import and export (H-01-T21), on the B-03 import framework.

**Import** — entity ``items.item`` (``numo9.imports.fields``): a CSV or XLSX sheet, its columns
mapped to the fields below (suggested from the headers, English and French names). Rows match
existing items by **code**, then by **SKU** (case ignored) — never by name, so a re-import never
duplicates. Updates are **non-destructive**: a blank cell leaves the field as it is, ``__CLEAR__``
empties it. Accounts are given by code, the category by its full name ("Furniture › Chairs",
or just "Chairs" when unique), type as tracked / untracked / service, yes/no for the flags. A
dry run does all the work in a savepoint and rolls it back: its report (create / update /
unchanged / error per row, with the changes and the reasons) is exactly what the import does.
The import is one audit batch "Items import: <file>". A tracked item without inventory/COGS
accounts takes the organisation's (created when missing, H-01-T08).

**Export** — the same columns with the same headers (``export_rows``), so an exported file
imports back with 0 duplicates and 0 changes.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models.functions import Lower
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _l

from numo9.audit.batch import audit_batch
from numo9.imports.fields import ImportEntity, ImportField
from numo9.imports.mapping import check_mapping
from numo9.imports.parser import Sheet
from numo9.imports.report import CLEAR_TOKEN, Action, ImportReport, RowResult
from numo9.ledger.renumber import acting_as
from numo9.tenancy.context import current_org

from .categories import full_name
from .models import Item, ItemCategory, ItemStatus, ItemType

ITEM_IMPORT = ImportEntity(
    "items.item",
    _l("Items"),
    (
        ImportField(
            "code",
            _l("Code"),
            ("item code", "item #", "product code"),
            ("code", "code d'article", "code article"),
            match_key=True,
        ),
        ImportField("sku", _l("SKU"), ("sku", "stock keeping unit"), ("ugs",), match_key=True),
        ImportField(
            "name",
            _l("Name"),
            ("item name", "product", "product name"),
            ("nom", "nom de l'article", "produit"),
        ),
        ImportField("description", _l("Description"), ("sales description",), ("description",)),
        ImportField("type", _l("Type"), ("item type",), ("type", "type d'article")),
        ImportField(
            "barcode", _l("Barcode"), ("upc", "ean", "gtin"), ("code-barres", "code barres")
        ),
        ImportField("category", _l("Category"), ("item category",), ("catégorie",)),
        ImportField(
            "sales_price",
            _l("Sale price"),
            ("price", "unit price", "selling price"),
            ("prix", "prix de vente"),
        ),
        ImportField(
            "purchase_price",
            _l("Cost"),
            ("purchase price", "unit cost", "cost price"),
            ("coût", "prix d'achat"),
        ),
        ImportField(
            "sales_account", _l("Sales account"), ("revenue account",), ("compte de ventes",)
        ),
        ImportField(
            "purchase_account", _l("Purchase account"), ("expense account",), ("compte d'achats",)
        ),
        ImportField("inventory_account", _l("Inventory account"), (), ("compte de stock",)),
        ImportField(
            "cogs_account",
            _l("COGS account"),
            ("cost of goods sold account",),
            ("compte coût des ventes",),
        ),
        ImportField("is_sold", _l("Sold"), ("sell", "i sell this"), ("vendu",)),
        ImportField("is_purchased", _l("Purchased"), ("buy", "i buy this"), ("acheté",)),
        ImportField("status", _l("Status"), ("active",), ("statut",)),
    ),
)

ENTITY_KEY = ITEM_IMPORT.key
ACCOUNT_FIELDS = ("sales_account", "purchase_account", "inventory_account", "cogs_account")
MONEY_FIELDS = ("sales_price", "purchase_price")
TEXT_FIELDS = ("name", "description", "sku", "barcode")
YES = {"yes", "y", "true", "1", "oui", "o", "x"}
NO = {"no", "n", "false", "0", "non"}
TYPES = {
    "tracked": ItemType.TRACKED,
    "tracked stock": ItemType.TRACKED,
    "inventory": ItemType.TRACKED,
    "untracked": ItemType.UNTRACKED,
    "untracked goods": ItemType.UNTRACKED,
    "non-inventory": ItemType.UNTRACKED,
    "service": ItemType.SERVICE,
}


class _DryRun(Exception):
    pass


class _RowFailed(Exception):
    pass


def _cells(sheet: Sheet, columns: Mapping[str, str]) -> Iterable[tuple[int, dict[str, str]]]:
    index = {header: position for position, header in enumerate(sheet.headers)}
    mapped = [(index[h], f) for h, f in columns.items() if f and h in index]
    for row in sheet.rows:
        yield (
            row.number,
            {f: (row.cells[p] if p < len(row.cells) else "").strip() for p, f in mapped},
        )


def _plain(value: Any) -> Any:
    if value is None or isinstance(value, str | bool | int):
        return value
    if isinstance(value, Decimal):
        return f"{value:.4f}"
    return str(value)


class _Lookups:
    """Accounts by code and categories by full name, loaded once per import."""

    def __init__(self) -> None:
        from numo9.ledger.models import Account

        self.accounts = {a.code.upper(): a for a in Account.objects.filter(deleted_at__isnull=True)}
        categories = list(ItemCategory.objects.filter(deleted_at__isnull=True))
        self.categories: dict[str, list[ItemCategory]] = {}
        for category in categories:
            for name in {full_name(category).casefold(), category.name.casefold()}:
                self.categories.setdefault(name, []).append(category)


def _row_values(cells: dict[str, str], result: RowResult, lookups: _Lookups) -> dict[str, Any]:
    """Cells → field values; ``CLEAR`` empties; problems recorded on the result."""
    values: dict[str, Any] = {}
    for field, raw in cells.items():
        if raw == "" or field == "code":
            continue
        clear = raw == CLEAR_TOKEN
        if field in TEXT_FIELDS:
            values[field] = (
                None if clear and field in ("sku", "barcode") else ("" if clear else raw)
            )
        elif field in MONEY_FIELDS:
            if clear:
                values[field] = None
                continue
            try:
                amount = Decimal(raw.replace("$", "").replace(",", "").replace(" ", ""))
            except InvalidOperation:
                result.fail(
                    field,
                    "inventory.import.number",
                    _("%(value)s isn't an amount.") % {"value": raw},
                )
                continue
            values[field] = amount.quantize(Decimal("0.0001"))
        elif field == "type":
            found = TYPES.get(raw.casefold())
            if found is None:
                result.fail(
                    field,
                    "inventory.import.type",
                    _("Use tracked, untracked or service, not %(value)s.") % {"value": raw},
                )
            else:
                values[field] = found
        elif field in ("is_sold", "is_purchased"):
            if raw.casefold() in YES:
                values[field] = True
            elif raw.casefold() in NO:
                values[field] = False
            else:
                result.fail(field, "inventory.import.yes_no", _("Use yes or no."))
        elif field == "status":
            text = raw.casefold()
            if text in ("active", "actif", "yes"):
                values[field] = ItemStatus.ACTIVE
            elif text in ("archived", "archivé", "no"):
                values[field] = ItemStatus.ARCHIVED
            else:
                result.fail(field, "inventory.import.status", _("Use active or archived."))
        elif field in ACCOUNT_FIELDS:
            if clear:
                values[field] = None
                continue
            account = lookups.accounts.get(raw.upper())
            if account is None:
                result.fail(
                    field,
                    "inventory.import.account",
                    _("No account has the code %(code)s.") % {"code": raw},
                )
            else:
                values[field] = account
        elif field == "category":
            if clear:
                values[field] = None
                continue
            found_categories = lookups.categories.get(raw.casefold(), [])
            if len(found_categories) != 1:
                result.fail(
                    field,
                    "inventory.import.category",
                    _("No category is called %(name)s.") % {"name": raw}
                    if not found_categories
                    else _("Several categories are called %(name)s: give the full name.")
                    % {"name": raw},
                )
            else:
                values[field] = found_categories[0]
    return values


def _match(cells: dict[str, str], result: RowResult) -> Item | None:
    code, sku = cells.get("code", ""), cells.get("sku", "")
    items = Item.objects.filter(deleted_at__isnull=True)
    by_code = items.annotate(c=Lower("code")).filter(c=code.casefold()).first() if code else None
    by_sku = (
        items.annotate(s=Lower("sku")).filter(s=sku.casefold()).first()
        if sku and sku != CLEAR_TOKEN
        else None
    )
    if by_code and by_sku and by_code.pk != by_sku.pk:
        result.fail(
            "sku",
            "inventory.import.conflict",
            _("Code %(code)s and SKU %(sku)s are two different items.")
            % {"code": code, "sku": sku},
        )
        raise _RowFailed
    return by_code or by_sku


def _messages(error: ValidationError) -> list[tuple[str, str, str]]:
    found = []
    for field, items in getattr(error, "error_dict", {"": error.error_list}).items():
        for item in items:
            for message in item.messages:
                found.append((field, item.code or "invalid", message))
    return found


def _import_row(cells: dict[str, str], result: RowResult, lookups: _Lookups, actor: Any) -> None:
    from . import provisioning

    item = _match(cells, result)
    values = _row_values(cells, result, lookups)
    if result.action == Action.ERROR:
        raise _RowFailed
    if item is None:
        if not cells.get("code") or not values.get("name"):
            result.fail(
                "code" if not cells.get("code") else "name",
                "inventory.import.required",
                _("A new item needs a code and a name."),
            )
            raise _RowFailed
        item = Item(organisation=current_org(), code=cells["code"], type=ItemType.SERVICE)
        result.action = Action.CREATE
    changes: dict[str, list[Any]] = {}
    for field, value in values.items():
        before = getattr(item, field)
        if result.action == Action.CREATE or before != value:
            changes[field] = [
                _plain(before) if result.action != Action.CREATE else None,
                _plain(value),
            ]
            setattr(item, field, value)
    if result.action != Action.CREATE:
        if not changes:
            result.label = str(item)
            result.key = result.key or item.code
            return
        result.action = Action.UPDATE
    if item.type == ItemType.TRACKED and (
        item.inventory_account_id is None or item.cogs_account_id is None
    ):
        accounts = provisioning.apply(item.organisation, actor=actor)
        item.inventory_account = item.inventory_account or accounts[provisioning.INVENTORY]
        item.cogs_account = item.cogs_account or accounts[provisioning.COGS]
    try:
        item.save()
    except ValidationError as error:
        for field, code, message in _messages(error):
            result.fail(field, code, message)
        raise _RowFailed from None
    result.changes = changes
    result.label = str(item)
    result.key = result.key or item.code


def import_items(
    sheet: Sheet,
    columns: Mapping[str, str],
    *,
    apply: bool = False,
    actor: Any = None,
    filename: str = "",
) -> ImportReport:
    """Dry-run (default) or apply a mapped items sheet (module docstring)."""
    organisation = current_org()
    if organisation is None:
        raise ValueError("Import items only with an active organisation.")
    check_mapping(ENTITY_KEY, columns)
    report = ImportReport(ENTITY_KEY, applied=apply)
    seen: dict[str, int] = {}
    label = _("Items import: %(file)s") % {"file": filename or sheet.name}
    lookups = _Lookups()
    try:
        with (
            acting_as(actor),
            transaction.atomic(),
            audit_batch(label, organisation=organisation, meta={"file": filename}),
        ):
            for number, cells in _cells(sheet, columns):
                result = RowResult(number, cells.get("code") or cells.get("sku") or "")
                report.rows.append(result)
                key = (cells.get("code") or "").casefold()
                if key:
                    first = seen.setdefault(key, number)
                    if first != number:
                        result.fail(
                            "code",
                            "inventory.import.duplicate_row",
                            _("Row %(row)s already has this code.") % {"row": first},
                        )
                        continue
                try:
                    with transaction.atomic():
                        _import_row(cells, result, lookups, actor)
                except _RowFailed:
                    if result.action != Action.ERROR:
                        result.action = Action.ERROR
            if not apply:
                raise _DryRun
    except _DryRun:
        pass
    return report


# ---- export ------------------------------------------------------------------------------------

EXPORT_FIELDS = tuple(f.key for f in ITEM_IMPORT.fields)


def _export_value(item: Item, field: str, names: dict[int, str]) -> str:
    value = getattr(item, field)
    if field == "category":
        return names.get(item.category_id, "") if item.category_id else ""
    if field in ACCOUNT_FIELDS:
        return value.code if value is not None else ""
    if field in MONEY_FIELDS:
        return f"{value:.4f}" if value is not None else ""
    if field in ("is_sold", "is_purchased"):
        return "yes" if value else "no"
    return "" if value is None else str(value)


def export_rows(items: Iterable[Item]) -> tuple[list[str], list[list[str]]]:
    items = list(items)
    categories = {i.category_id for i in items if i.category_id}
    names = {c.pk: full_name(c) for c in ItemCategory._base_manager.filter(pk__in=categories)}
    headers = [str(ITEM_IMPORT.field(f).label) for f in EXPORT_FIELDS]
    rows = [[_export_value(item, f, names) for f in EXPORT_FIELDS] for item in items]
    return headers, rows


def export_csv(items: Iterable[Item]) -> bytes:
    headers, rows = export_rows(items)
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(headers)
    writer.writerows(rows)
    return ("﻿" + buffer.getvalue()).encode("utf-8")


def export_xlsx(items: Iterable[Item]) -> bytes:
    from openpyxl import Workbook

    headers, rows = export_rows(items)
    book = Workbook()
    sheet = book.active
    assert sheet is not None  # noqa: S101 — a new workbook has one sheet
    sheet.title = str(_("Items"))
    sheet.append(headers)
    for row in rows:
        sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
