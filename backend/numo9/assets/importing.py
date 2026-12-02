"""Fixed-asset import (I-01-T20), on the B-03 import framework (as the contacts, chart and items
imports).

Entity ``assets.fixed_asset`` (``numo9.imports.fields``): a CSV or XLSX sheet, its columns mapped
to the fields below (suggested from English and French headers). Rows match existing assets by
**asset number** (case ignored) — so a re-import never duplicates: an unchanged row is
``unchanged``, a changed one an ``update`` with its ``[before, after]``. Updates are
non-destructive: a blank cell leaves the field as it is, ``__CLEAR__`` empties it.

Cells: the asset type by name (``Furniture and fixtures``; required for a new asset), dates as
``2026-07-01`` (or ``2026/07/01``; Excel dates arrive as ISO), amounts with or without ``$`` and
thousands separators, the book method as straight-line / declining balance (``sl`` / ``db``), the
convention full month / half month, the CCA class by number (``8``, ``10.1`` — the version in
force on the in-service date), yes / no for the half-year rule, and the status draft or
registered (default: registered for a complete row, else draft). **Opening accumulated
amortization** brings in what was amortized before the register's start date (the conversion
date, I-01-T08) for an asset bought earlier.

New rows take their type's book and CCA defaults for what the row doesn't say
(``creation.apply_type_defaults``); every row goes through the model's rules
(``validation.asset_errors``) and a registered row through the registration rules — each
problem a row error naming the column. A dry run does all the work in a savepoint and rolls it
back, so its report (create / update / unchanged / error per row) is exactly what the import
does. The import is one audit batch "Fixed assets import: <file>".
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Iterable, Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _l

from numo9.audit.batch import audit_batch
from numo9.imports.fields import ImportEntity, ImportField
from numo9.imports.mapping import check_mapping
from numo9.imports.parser import Sheet
from numo9.imports.report import CLEAR_TOKEN, Action, ImportReport, RowResult
from numo9.ledger.renumber import acting_as
from numo9.tenancy.context import current_org

from .creation import apply_type_defaults
from .models import AssetStatus, AssetType, Convention, DepreciationMethod, FixedAsset, class_on

ASSET_IMPORT = ImportEntity(
    "assets.fixed_asset",
    _l("Fixed assets"),
    (
        ImportField(
            "number",
            _l("Asset number"),
            ("number", "asset #", "asset no", "asset id", "tag"),
            ("numéro", "numéro d'immobilisation", "no d'actif"),
            match_key=True,
        ),
        ImportField(
            "name",
            _l("Name"),
            ("asset", "asset name", "description"),
            ("nom", "immobilisation", "description"),
        ),
        ImportField(
            "asset_type",
            _l("Asset type"),
            ("type", "asset class", "category"),
            ("type", "type d'immobilisation", "catégorie"),
        ),
        ImportField("serial_number", _l("Serial number"), ("serial", "serial #"), ("no de série",)),
        ImportField("location", _l("Location"), ("site", "department"), ("emplacement",)),
        ImportField(
            "purchase_date",
            _l("Purchase date"),
            ("date purchased", "acquired", "acquisition date"),
            ("date d'achat", "date d'acquisition"),
        ),
        ImportField(
            "in_service_date",
            _l("In-service date"),
            ("in service", "available for use", "depreciation start date"),
            ("date de mise en service",),
        ),
        ImportField(
            "cost",
            _l("Cost"),
            ("purchase price", "cost price", "capital cost"),
            ("coût", "coût en capital", "prix d'achat"),
        ),
        ImportField(
            "residual_value",
            _l("Residual value"),
            ("residual", "salvage value"),
            ("valeur résiduelle",),
        ),
        ImportField(
            "book_method",
            _l("Book method"),
            ("depreciation method", "amortization method", "method"),
            ("méthode", "méthode d'amortissement"),
        ),
        ImportField(
            "book_rate",
            _l("Book rate (%)"),
            ("rate", "depreciation rate", "amortization rate"),
            ("taux", "taux d'amortissement"),
        ),
        ImportField(
            "useful_life_months",
            _l("Useful life (months)"),
            ("useful life", "life (months)", "effective life"),
            ("durée de vie", "durée de vie utile (mois)"),
        ),
        ImportField("convention", _l("Convention"), ("averaging method",), ("convention",)),
        ImportField(
            "cca_class",
            _l("CCA class"),
            ("class", "tax class", "cca"),
            ("catégorie de dpa", "catégorie dpa", "dpa"),
        ),
        ImportField(
            "half_year_rule",
            _l("Half-year rule"),
            ("half year",),
            ("règle de la demi-année",),
        ),
        ImportField(
            "opening_accum_dep",
            _l("Opening accumulated amortization"),
            (
                "accumulated depreciation",
                "accumulated amortization",
                "opening accumulated depreciation",
            ),
            ("amortissement cumulé", "amortissement cumulé d'ouverture"),
        ),
        ImportField("status", _l("Status"), ("state",), ("statut",)),
    ),
)

ENTITY_KEY = ASSET_IMPORT.key
MONEY_FIELDS = ("cost", "residual_value", "opening_accum_dep")
DATE_FIELDS = ("purchase_date", "in_service_date")
TEXT_FIELDS = ("name", "serial_number", "location")
YES = {"yes", "y", "true", "1", "oui", "o", "x"}
NO = {"no", "n", "false", "0", "non"}
METHODS = {
    "sl": DepreciationMethod.STRAIGHT_LINE,
    "straight-line": DepreciationMethod.STRAIGHT_LINE,
    "straight line": DepreciationMethod.STRAIGHT_LINE,
    "linéaire": DepreciationMethod.STRAIGHT_LINE,
    "db": DepreciationMethod.DECLINING_BALANCE,
    "declining balance": DepreciationMethod.DECLINING_BALANCE,
    "declining-balance": DepreciationMethod.DECLINING_BALANCE,
    "diminishing value": DepreciationMethod.DECLINING_BALANCE,
    "dégressif": DepreciationMethod.DECLINING_BALANCE,
}
CONVENTIONS = {
    "full month": Convention.FULL_MONTH,
    "full_month": Convention.FULL_MONTH,
    "half month": Convention.HALF_MONTH,
    "half_month": Convention.HALF_MONTH,
}
STATUSES = {
    "draft": AssetStatus.DRAFT,
    "brouillon": AssetStatus.DRAFT,
    "registered": AssetStatus.REGISTERED,
    "enregistré": AssetStatus.REGISTERED,
}
DATE_PATTERN = re.compile(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$")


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
        return f"{value:.2f}"
    if isinstance(value, dt.date):
        return value.isoformat()
    return str(value)


def _date(raw: str) -> dt.date | None:
    found = DATE_PATTERN.match(raw)
    if not found:
        return None
    try:
        return dt.date(int(found[1]), int(found[2]), int(found[3]))
    except ValueError:
        return None


def _row_values(
    cells: dict[str, str], result: RowResult, types: dict[str, AssetType]
) -> dict[str, Any]:
    """Cells → field values (the CCA class as its number, resolved later on the date)."""
    values: dict[str, Any] = {}
    for field, raw in cells.items():
        if raw == "" or field == "number":
            continue
        clear = raw == CLEAR_TOKEN
        if field in TEXT_FIELDS:
            values[field] = "" if clear else raw
        elif field in MONEY_FIELDS:
            if clear:
                values[field] = Decimal("0.00")
                continue
            try:
                amount = Decimal(raw.replace("$", "").replace(",", "").replace(" ", ""))
            except InvalidOperation:
                result.fail(
                    field, "assets.import.number", _("%(value)s isn't an amount.") % {"value": raw}
                )
                continue
            values[field] = amount.quantize(Decimal("0.01"))
        elif field in DATE_FIELDS:
            if clear:
                values[field] = None
                continue
            day = _date(raw)
            if day is None:
                result.fail(
                    field,
                    "assets.import.date",
                    _("%(value)s isn't a date: use 2026-07-01.") % {"value": raw},
                )
            else:
                values[field] = day
        elif field == "book_rate":
            if clear:
                values[field] = None
                continue
            try:
                values[field] = Decimal(raw.replace("%", "").strip()).quantize(Decimal("0.01"))
            except InvalidOperation:
                result.fail(
                    field, "assets.import.rate", _("%(value)s isn't a rate.") % {"value": raw}
                )
        elif field == "useful_life_months":
            if clear:
                values[field] = None
            elif raw.isdigit():
                values[field] = int(raw)
            else:
                result.fail(
                    field, "assets.import.life", _("Enter the useful life as whole months.")
                )
        elif field == "book_method":
            method = METHODS.get(raw.casefold())
            if method is None:
                result.fail(
                    field,
                    "assets.import.method",
                    _("Use straight-line or declining balance, not %(value)s.") % {"value": raw},
                )
            else:
                values[field] = method
        elif field == "convention":
            found = CONVENTIONS.get(raw.casefold())
            if found is None:
                result.fail(field, "assets.import.convention", _("Use full month or half month."))
            else:
                values[field] = found
        elif field == "half_year_rule":
            if raw.casefold() in YES:
                values[field] = True
            elif raw.casefold() in NO:
                values[field] = False
            else:
                result.fail(field, "assets.import.yes_no", _("Use yes or no."))
        elif field == "status":
            found_status = STATUSES.get(raw.casefold())
            if found_status is None:
                result.fail(field, "assets.import.status", _("Use draft or registered."))
            else:
                values[field] = found_status
        elif field == "asset_type":
            kind = types.get(raw.casefold())
            if kind is None:
                result.fail(
                    field,
                    "assets.import.asset_type",
                    _("No asset type is called %(name)s.") % {"name": raw},
                )
            else:
                values[field] = kind
        elif field == "cca_class":
            values[field] = None if clear else raw.removeprefix("Class ").strip()
    return values


def _messages(error: ValidationError) -> list[tuple[str, str, str]]:
    found = []
    grouped = error.error_dict if hasattr(error, "error_dict") else {"": error.error_list}
    for field, items in grouped.items():
        for item in items:
            for message in item.messages:
                found.append((field, item.code or "invalid", message))
    return found


def _import_row(
    cells: dict[str, str], result: RowResult, types: dict[str, AssetType], actor: Any
) -> None:
    from .register import register_asset

    number = cells.get("number", "")
    asset = (
        FixedAsset.objects.filter(deleted_at__isnull=True, number__iexact=number).first()
        if number
        else None
    )
    values = _row_values(cells, result, types)
    if result.action == Action.ERROR:
        raise _RowFailed
    wanted_status = values.pop("status", None)
    class_no = values.pop("cca_class", "")
    if asset is None:
        if not values.get("name") or values.get("asset_type") is None:
            result.fail(
                "name" if not values.get("name") else "asset_type",
                "assets.import.required",
                _("A new asset needs a name and an asset type."),
            )
            raise _RowFailed
        asset = FixedAsset(organisation=current_org(), number=number)
        asset.created_by_id = getattr(actor, "pk", None)
        result.action = Action.CREATE
    elif wanted_status == AssetStatus.DRAFT and not asset.is_draft:
        result.fail(
            "status",
            "assets.import.status_back",
            _("%(asset)s is registered: it can't go back to draft.") % {"asset": asset},
        )
        raise _RowFailed
    tracked = (*values, "half_year_rule")
    record: FixedAsset = asset

    def snapshot() -> dict[str, Any]:
        state = {f: _plain(getattr(record, f)) for f in tracked}
        state["asset_type"] = record.asset_type.name if record.asset_type_id else None
        state["cca_class"] = record.cca_class.class_no if record.cca_class is not None else None
        return state

    before = snapshot() if result.action != Action.CREATE else {}
    for field, value in values.items():
        setattr(asset, field, value)
    if asset.in_service_date is None and asset.purchase_date is not None:
        asset.in_service_date = asset.purchase_date
    if class_no is None:
        asset.cca_class = None
    elif class_no:
        day = asset.in_service_date or asset.purchase_date or dt.date.today()
        found = class_on(class_no, day)
        if found is None:
            result.fail(
                "cca_class",
                "assets.import.cca_class",
                _("Class %(n)s isn't available for property put in service on %(day)s.")
                % {"n": class_no, "day": day.isoformat()},
            )
            raise _RowFailed
        asset.cca_class = found
        if "half_year_rule" not in values:
            asset.half_year_rule = found.half_year_rule
    if result.action == Action.CREATE:
        explicit = frozenset(values) | ({"cca_class"} if class_no or class_no is None else set())
        apply_type_defaults(asset, explicit=explicit)
    after = snapshot()
    changes: dict[str, list[Any]] = {
        field: [before.get(field), new]
        for field, new in after.items()
        if result.action == Action.CREATE or before.get(field) != new
    }
    if result.action == Action.CREATE:
        changes = {k: v for k, v in changes.items() if v[1] not in (None, "")}
    register = wanted_status == AssetStatus.REGISTERED or (
        wanted_status is None and result.action == Action.CREATE
    )
    if result.action != Action.CREATE:
        if not changes and not (register and asset.is_draft and wanted_status):
            result.label, result.key = str(asset), asset.number
            return
        result.action = Action.UPDATE
    try:
        asset.save()
        if asset.is_draft and register:
            from .validation import asset_errors

            complete = not asset_errors(asset, registering=True)
            if wanted_status == AssetStatus.REGISTERED or complete:
                asset = register_asset(asset, actor)
                changes["status"] = [AssetStatus.DRAFT, AssetStatus.REGISTERED]
    except ValidationError as error:
        for field, code, message in _messages(error):
            result.fail(field, code, message)
        raise _RowFailed from None
    result.changes = changes
    result.label, result.key = str(asset), asset.number


def import_assets(
    sheet: Sheet,
    columns: Mapping[str, str],
    *,
    apply: bool = False,
    actor: Any = None,
    filename: str = "",
) -> ImportReport:
    """Dry-run (default) or apply a mapped fixed-asset sheet (module docstring)."""
    organisation = current_org()
    if organisation is None:
        raise ValueError("Import fixed assets only with an active organisation.")
    check_mapping(ENTITY_KEY, columns)
    report = ImportReport(ENTITY_KEY, applied=apply)
    seen: dict[str, int] = {}
    label = _("Fixed assets import: %(file)s") % {"file": filename or sheet.name}
    types = {t.name.casefold(): t for t in AssetType.objects.filter(deleted_at__isnull=True)}
    try:
        with (
            acting_as(actor),
            transaction.atomic(),
            audit_batch(label, organisation=organisation, meta={"file": filename}),
        ):
            for number, cells in _cells(sheet, columns):
                result = RowResult(number, cells.get("number") or "")
                report.rows.append(result)
                key = (cells.get("number") or "").casefold()
                if key:
                    first = seen.setdefault(key, number)
                    if first != number:
                        result.fail(
                            "number",
                            "assets.import.duplicate_row",
                            _("Row %(row)s already has this asset number.") % {"row": first},
                        )
                        continue
                try:
                    with transaction.atomic():
                        _import_row(cells, result, types, actor)
                except _RowFailed:
                    if result.action != Action.ERROR:
                        result.action = Action.ERROR
            if not apply:
                raise _DryRun
    except _DryRun:
        pass
    return report
