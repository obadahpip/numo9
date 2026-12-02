"""Create assets from a bill line (I-01-T11) — one, or the line split into several.

``create_from_bill_line(line, user, splits=…, count=…, asset_type=…, register=…)`` turns a
posted bill line coded to a fixed-asset account into draft assets (registered too when
``register``), in one transaction:

- the line must be on a posted bill (``links.check_source`` rules) and coded to an asset type's
  cost account — the type is ``asset_type`` when given (its cost account must be the line's),
  else the type of that account (``creation.type_for_account``); none → refused with the hint to
  add one (``assets.asset.no_type_for_account``);
- what can still be allocated is the line's cost **net of recoverable tax**
  (``links.bill_line_cost``: net + the tax it can't claim, at the bill's rate) less what the
  line's live assets already cost;
- **one asset** (no ``splits``, ``count`` 1) takes all of it; ``count`` N splits it evenly, the
  penny difference on the last asset; ``splits`` gives each asset's name / cost / serial number /
  location — every split names a cost, or none does (then even). The split costs must add up to
  exactly what is left (``assets.asset.split_total`` — "Split totals must equal line amount (net
  of recoverable tax)"); none may be zero;
- every asset starts from its type (``creation.apply_type_defaults``), is named after the line
  (description, else the item, numbered "(2 of 3)" when split), purchased and in service on the
  bill date, and linked to the line (``source_bill_line``).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .creation import apply_type_defaults, type_for_account
from .links import LINKABLE_BILL_STATUSES, ZERO, bill_line_cost
from .models import AssetsError, AssetType, FixedAsset
from .register import register_asset

MAX_SPLITS = 500
CENT = Decimal("0.01")


@dataclass(frozen=True)
class Split:
    """One asset of a split line: what the person typed (empty = the default)."""

    name: str = ""
    cost: Decimal | None = None
    serial_number: str = ""
    location: str = ""


def remaining_cost(line: Any) -> Decimal:
    """The line's cost net of recoverable tax less what its live assets already cost."""
    used = sum(
        (
            Decimal(a.cost)
            for a in FixedAsset._base_manager.filter(
                organisation_id=line.organisation_id,
                source_bill_line=line,
                deleted_at__isnull=True,
            )
        ),
        ZERO,
    )
    return bill_line_cost(line) - used


def even_costs(total: Decimal, count: int) -> list[Decimal]:
    """``total`` in ``count`` equal parts to the cent, the remainder on the last part."""
    part = (total / count).quantize(CENT, rounding=ROUND_DOWN)
    return [part] * (count - 1) + [total - part * (count - 1)]


def _line_name(line: Any) -> str:
    text = " ".join((line.description or "").split())
    if not text and line.item_id is not None:
        text = str(line.item)
    return (text or _("Asset from bill %(number)s") % {"number": line.document.number})[:180]


def _check_line(line: Any, asset_type: AssetType | None) -> AssetType:
    bill = line.document
    if bill.status not in LINKABLE_BILL_STATUSES or bill.deleted_at is not None:
        raise AssetsError.on(
            "source_bill_line",
            _("Approve the bill first: assets are created from a posted bill."),
            "assets.asset.source_bill_not_posted",
        )
    if line.account_id is None:
        raise AssetsError.on(
            "source_bill_line",
            _("Code the line to a fixed-asset account first."),
            "assets.asset.no_type_for_account",
        )
    if asset_type is None:
        asset_type = type_for_account(line.account)
        if asset_type is None:
            raise AssetsError.on(
                "source_bill_line",
                _(
                    "No asset type uses %(account)s as its cost account: add an asset type for "
                    "it, or recode the line."
                )
                % {"account": str(line.account)},
                "assets.asset.no_type_for_account",
            )
    elif asset_type.cost_account_id != line.account_id:
        raise AssetsError.on(
            "asset_type",
            _("%(type)s keeps its cost in %(account)s, not in the line's account.")
            % {"type": asset_type.name, "account": str(asset_type.cost_account)},
            "assets.asset.source_account",
        )
    return asset_type


def _costs(left: Decimal, splits: list[Split], count: int) -> list[Decimal]:
    if left <= 0:
        raise AssetsError.on(
            "splits",
            _("The line's cost is already in the register."),
            "assets.asset.line_allocated",
        )
    given = [s.cost for s in splits]
    if splits and all(c is not None for c in given):
        costs = [Decimal(c) for c in given if c is not None]
    elif splits and any(c is not None for c in given):
        raise AssetsError.on(
            "splits",
            _("Give every asset a cost, or none to split the line evenly."),
            "assets.asset.split_costs_partial",
        )
    else:
        costs = even_costs(left, max(len(splits), count, 1))
    if any(c <= 0 for c in costs):
        raise AssetsError.on(
            "splits", _("Every asset of a split costs more than zero."), "assets.asset.split_zero"
        )
    total = sum(costs, ZERO)
    if total != left:
        raise AssetsError.on(
            "splits",
            _(
                "The assets add up to %(total)s but the line's cost net of recoverable tax is "
                "%(line)s: the split must equal it (difference %(difference)s)."
            )
            % {
                "total": f"{total:,.2f}",
                "line": f"{left:,.2f}",
                "difference": f"{left - total:,.2f}",
            },
            "assets.asset.split_total",
        )
    return costs


def create_from_bill_line(
    line: Any,
    user: Any = None,
    *,
    splits: list[Split] | None = None,
    count: int = 1,
    asset_type: AssetType | None = None,
    register: bool = False,
) -> list[FixedAsset]:
    """The draft (or registered) assets made from ``line`` (module docstring)."""
    splits = list(splits or [])
    if not 1 <= max(len(splits), count) <= MAX_SPLITS:
        raise AssetsError.on(
            "splits",
            _("Split a line into 1 to 500 assets."),
            "assets.asset.split_count",
        )
    from numo9.audit.batch import audit_batch

    person = user if getattr(user, "is_authenticated", False) else None
    with org_context(line.organisation), transaction.atomic():
        from numo9.purchases.models import BillLine

        locked = BillLine._base_manager.select_for_update().get(pk=line.pk)
        bill = locked.document
        # I-01-T15: the assets of one line are one audit batch, each with its field diff.
        batch = audit_batch(
            _("Assets created from bill %(number)s") % {"number": bill.number or "—"},
            organisation=line.organisation,
            meta={"bill": str(bill.public_id), "bill_line": str(locked.public_id)},
        )
        with batch:
            return _create(locked, person, splits, count, asset_type, register)


def _create(
    locked: Any,
    person: Any,
    splits: list[Split],
    count: int,
    asset_type: AssetType | None,
    register: bool,
) -> list[FixedAsset]:
    kind = _check_line(locked, asset_type)
    costs = _costs(remaining_cost(locked), splits, count)
    bill = locked.document
    base_name = _line_name(locked)
    created = []
    for index, cost in enumerate(costs):
        split = splits[index] if index < len(splits) else Split()
        name = split.name.strip() or (
            base_name
            if len(costs) == 1
            else _("%(name)s (%(n)s of %(count)s)")
            % {"name": base_name, "n": index + 1, "count": len(costs)}
        )
        asset = FixedAsset(
            organisation=locked.organisation,
            asset_type=kind,
            name=name,
            serial_number=split.serial_number.strip(),
            location=split.location.strip(),
            purchase_date=bill.date,
            in_service_date=bill.date,
            cost=cost,
            source_bill_line=locked,
            created_by=person,
        )
        apply_type_defaults(asset)
        asset.save()
        created.append(register_asset(asset, person) if register else asset)
    return created
