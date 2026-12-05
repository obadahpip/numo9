"""Create draft purchase orders from reorder suggestions (H-07-T05), through E-01.

``create_draft_pos(organisation, user, picks)`` — ``picks``: the rules chosen on the suggestions
screen (``Pick(rule, qty=None, supplier=None)``: a quantity typed over the suggestion, a supplier
chosen for an item without a preferred one, or another supplier). In one transaction:

1. each rule's suggestion is computed afresh (``suggestions.build``): the quantity is the typed
   one, else the suggestion's; the supplier the chosen one, else the preferred supplier;
2. refused, with nothing created, when a pick has **no supplier** ("Choose a supplier for
   CH-100 first.", ``inventory.reorder.no_supplier``), a quantity of zero or less
   (``inventory.reorder.quantity``), or a rule of another organisation / a removed rule;
3. **one draft PO per supplier** (E-01 ``PurchaseOrder``, status draft, dated the organisation's
   today, created by the person, reference "Reorder suggestions"), one line per pick in pick
   order: the item with its description and purchase account (``apply_item``), its purchase tax
   code, the base unit, the quantity and the unit cost — the supplier's last cost when the link is
   in CAD, else the item's purchase price (``suggestions.unit_cost_for``); totals through E-01's
   ``recalculate``. The same item twice for one supplier (two locations) gives two lines.

Returns the POs in supplier order (by name). Nothing is submitted: the review drawer submits.

H-11-T10: each draft PO gets an audit event ``inventory.reorder.drafted`` naming, per line, the
item, quantity, EOQ status and the **formula versions** the suggestion used — the record of which
EOQ / safety-stock / reorder-point version a quantity came from.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from . import suggestions as suggestions_module
from .models import InventoryError, ReorderRule, StockLevel
from .stock import item_label
from .suggestions import build, on_order_by_item, round_up, unit_cost_for

ZERO = Decimal(0)


@dataclass(frozen=True)
class Pick:
    rule: ReorderRule
    qty: Decimal | None = None
    supplier: Any = None


def _link(organisation: Any, item: Any, supplier: Any) -> Any:
    from numo9.items.models import ItemSupplier

    rows = ItemSupplier._base_manager.filter(
        organisation_id=organisation.pk, item_id=item.pk, deleted_at__isnull=True
    ).select_related("supplier")
    if supplier is not None:
        return rows.filter(supplier_id=supplier.pk).first()
    return rows.filter(preferred=True).first()


def _check_supplier(organisation: Any, supplier: Any) -> None:
    if supplier.organisation_id != organisation.pk or not supplier.is_supplier:
        raise InventoryError.on(
            "supplier",
            _("%(name)s isn't a supplier of this organisation: add the supplier role first.")
            % {"name": supplier.display_name},
            "inventory.reorder.not_supplier",
        )


def create_draft_pos(organisation: Any, user: Any, picks: Sequence[Pick]) -> list[Any]:
    """See the module docstring."""
    from numo9.documents.lines import PURCHASE, apply_item
    from numo9.orgsettings.locks import local_date
    from numo9.purchases.approvals import recalculate
    from numo9.purchases.models import PurchaseOrder, PurchaseOrderLine

    from .locations import default_location

    if not picks:
        raise InventoryError(
            _("Choose at least one suggestion to order."), code="inventory.reorder.empty"
        )
    person = user if getattr(user, "is_authenticated", False) else None
    with org_context(organisation), transaction.atomic():
        receiving = default_location(organisation)
        items = sorted({p.rule.item_id for p in picks})
        ordered = on_order_by_item(organisation, items)
        levels = {
            (lvl.item_id, lvl.location_id): lvl
            for lvl in StockLevel._base_manager.filter(
                organisation_id=organisation.pk, item_id__in=items
            )
        }
        by_supplier: dict[int, tuple[Any, list[tuple[Any, Decimal, Decimal | None, Any]]]] = {}
        with suggestions_module.eoq_scope(organisation):  # one EOQ engine for every pick
            _collect(organisation, picks, receiving, ordered, levels, by_supplier)
        today = local_date(organisation, timezone.now())
        orders: list[Any] = []
        for supplier, lines in sorted(
            by_supplier.values(), key=lambda pair: str(pair[0].display_name).lower()
        ):
            order = PurchaseOrder(
                organisation=organisation,
                contact=supplier,
                date=today,
                reference=_("Reorder suggestions"),
                created_by=person,
            )
            order.save()
            for position, (item, qty, cost, _suggestion) in enumerate(lines):
                line = PurchaseOrderLine(organisation=organisation, document=order)
                apply_item(line, item, PURCHASE)
                line.position = position
                line.entered_unit = item.base_unit
                line.quantity = qty
                line.unit_price = cost if cost is not None else ZERO
                line.tax_code = item.purchase_tax_code
                line.save()
            _audit_drafted(order, lines, user)
            orders.append(recalculate(order))
        return orders


def _audit_drafted(order: Any, lines: Sequence[tuple[Any, Decimal, Any, Any]], user: Any) -> None:
    from numo9.audit.service import record

    record(
        "inventory.reorder.drafted",
        obj=order,
        meta={
            "lines": [
                {
                    "item": item.code,
                    "qty": str(qty),
                    "eoq_status": suggestion.eoq_status,
                    "formula_versions": suggestion.formula_versions,
                }
                for item, qty, _cost, suggestion in lines
            ]
        },
        actor=user,
    )


def _collect(
    organisation: Any,
    picks: Sequence[Pick],
    receiving: Any,
    ordered: dict[int, Decimal],
    levels: dict[tuple[int, int], Any],
    by_supplier: dict[int, tuple[Any, list[tuple[Any, Decimal, Decimal | None, Any]]]],
) -> None:
    """Each pick's suggestion afresh, grouped by supplier (module docstring, steps 1–2)."""
    for pick in picks:
        rule = pick.rule
        if rule.organisation_id != organisation.pk or rule.deleted_at is not None:
            raise InventoryError(
                _("That reorder rule no longer exists: refresh the suggestions."),
                code="inventory.reorder.rule",
            )
        item = rule.item
        if pick.supplier is not None:
            _check_supplier(organisation, pick.supplier)
        link = _link(organisation, item, pick.supplier)
        supplier = pick.supplier or (link.supplier if link is not None else None)
        if supplier is None:
            raise InventoryError.on(
                "supplier",
                _("Choose a supplier for %(item)s first: it has no preferred supplier.")
                % {"item": item_label(item)},
                "inventory.reorder.no_supplier",
            )
        on_order = ordered.get(item.pk, ZERO) if rule.location_id == receiving.pk else ZERO
        suggestion = build(rule, levels.get((item.pk, rule.location_id)), on_order, link)
        qty = round_up(Decimal(pick.qty), item, None) if pick.qty is not None else suggestion.qty
        if qty <= 0:
            raise InventoryError.on(
                "qty",
                _("Enter a quantity above zero to order %(item)s.") % {"item": item_label(item)},
                "inventory.reorder.quantity",
            )
        entry = by_supplier.setdefault(supplier.pk, (supplier, []))
        entry[1].append((item, qty, unit_cost_for(item, link), suggestion))
