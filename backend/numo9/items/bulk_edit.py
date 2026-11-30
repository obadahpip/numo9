"""Bulk edit of items (H-01-T22), as a background job with a result per item.

Actions: ``category`` (set or clear the category), ``tax_codes`` (sales and/or purchase tax
code), ``accounts`` (sales, purchase, inventory and/or COGS account), ``archive`` and
``reactivate``. ``start_bulk_edit`` checks the selection and the values, then starts the job on
``JobRun`` (A-08); the job applies the change item by item — each save is audited and runs the
item's own rules (an inventory account on a service is refused for that item only) inside one
audit batch "Items bulk edit" — and its result holds one row per item: succeeded (with the
changes), skipped (nothing to change) or failed (the reason). ``apply_bulk`` is the job's body.
"""

from __future__ import annotations

import uuid
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from numo9.audit.batch import audit_batch
from numo9.bulk.models import RowOutcome
from numo9.jobs.models import JobRun

from .models import Item, ItemCategory, ItemStatus

ACTIONS = ("category", "tax_codes", "accounts", "archive", "reactivate")
MAX_ITEMS = 5_000
ACCOUNT_FIELDS = ("sales_account", "purchase_account", "inventory_account", "cogs_account")
TAX_FIELDS = ("sales_tax_code", "purchase_tax_code")


class BulkRefused(ValidationError):
    pass


def _refuse(field: str, message: str, code: str) -> BulkRefused:
    return BulkRefused({field: ValidationError(message, code=code)})


def clean_values(action: str, values: dict[str, Any]) -> dict[str, Any]:
    """The action's fields as public ids (or None to clear); refuses unknown or empty input."""
    if action not in ACTIONS:
        raise _refuse(
            "action",
            _("Choose category, tax codes, accounts, archive or reactivate."),
            "inventory.bulk.action",
        )
    if action in ("archive", "reactivate"):
        return {}
    fields = {"category": ("category",), "tax_codes": TAX_FIELDS, "accounts": ACCOUNT_FIELDS}
    chosen = {f: values[f] for f in fields[action] if f in values}
    if not chosen:
        raise _refuse("values", _("Choose what to change."), "inventory.bulk.values")
    for field, value in chosen.items():
        if value is not None:
            try:
                chosen[field] = str(uuid.UUID(str(value)))
            except ValueError:
                raise _refuse(
                    field, _("This record doesn't exist."), "inventory.bulk.ref"
                ) from None
    return chosen


def _records(values: dict[str, Any]) -> dict[str, Any]:
    from numo9.ledger.models import Account
    from numo9.tax.models import TaxCode

    out: dict[str, Any] = {}
    for field, ref in values.items():
        if ref is None:
            out[field] = None
            continue
        model = (
            ItemCategory if field == "category" else Account if field in ACCOUNT_FIELDS else TaxCode
        )
        found = model.objects.filter(public_id=ref).first()
        if found is None:
            raise _refuse(field, _("This record doesn't exist."), "inventory.bulk.ref")
        out[field] = found
    return out


def _plain(value: Any) -> Any:
    return None if value is None else str(value)


def apply_bulk(action: str, item_ids: list[str], values: dict[str, Any]) -> dict[str, Any]:
    """Apply the change to each item (module docstring); the job's result."""
    records = _records(values)
    items = {
        str(i.public_id): i
        for i in Item.objects.filter(public_id__in=item_ids, deleted_at__isnull=True)
    }
    rows: list[dict[str, Any]] = []
    with audit_batch(_("Items bulk edit"), meta={"action": action, "count": len(item_ids)}):
        for item_id in item_ids:
            item = items.get(item_id)
            row: dict[str, Any] = {"id": item_id, "label": str(item) if item else "", "changes": {}}
            rows.append(row)
            if item is None:
                row.update(outcome=RowOutcome.FAILED.value, message=_("This item doesn't exist."))
                continue
            if action in ("archive", "reactivate"):
                wanted = {
                    "status": ItemStatus.ARCHIVED if action == "archive" else ItemStatus.ACTIVE
                }
            else:
                wanted = records
            changes = {
                f: [_plain(getattr(item, f)), _plain(v)]
                for f, v in wanted.items()
                if getattr(item, f) != v
            }
            if not changes:
                row.update(outcome=RowOutcome.SKIPPED.value, message=_("Nothing to change."))
                continue
            try:
                with transaction.atomic():
                    for field, value in wanted.items():
                        setattr(item, field, value)
                    item.save()
            except ValidationError as error:
                item.refresh_from_db()
                row.update(outcome=RowOutcome.FAILED.value, message=" ".join(error.messages))
                continue
            row.update(outcome=RowOutcome.SUCCEEDED.value, message="", changes=changes)
    counts = {
        o: sum(1 for r in rows if r["outcome"] == o)
        for o in (RowOutcome.SUCCEEDED.value, RowOutcome.SKIPPED.value, RowOutcome.FAILED.value)
    }
    return {"action": action, "counts": counts, "rows": rows}


def start_bulk_edit(
    organisation: Any, user: Any, action: str, item_ids: list[Any], values: dict[str, Any]
) -> JobRun:
    from numo9.jobs.runtime import start_job

    from .tasks import run_items_bulk_edit

    cleaned = clean_values(action, values)
    wanted = []
    for value in item_ids:
        try:
            wanted.append(str(uuid.UUID(str(value))))
        except ValueError:
            raise _refuse(
                "items", _("Choose items from the list."), "inventory.bulk.items"
            ) from None
    wanted = list(dict.fromkeys(wanted))
    if not wanted:
        raise _refuse("items", _("Select at least one item."), "inventory.bulk.empty")
    if len(wanted) > MAX_ITEMS:
        raise _refuse(
            "items",
            _("Select at most %(max)s items at a time.") % {"max": MAX_ITEMS},
            "inventory.bulk.too_many",
        )
    _records(cleaned)  # unknown references are refused before the job starts
    return start_job(
        run_items_bulk_edit,
        organisation=organisation,
        created_by=user,
        action=action,
        items=wanted,
        values=cleaned,
    )
