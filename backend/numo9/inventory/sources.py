"""Where a stock movement came from, for people (H-03-T11 stock card, H-04-T16 drill links).

``describe(movements)`` → ``{(source_type, source_id): {"type", "label", "url"}}`` for the
movements' sources, one query per source type. Each source type has a resolver
(``register(source_type, resolver)``): ``resolver(ids) -> {id: (label, path)}`` where ``path`` is
the page under ``/o/<org>/`` (``sales/invoices/<id>``). Unknown or deleted sources come back with
the type as label and no URL.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable
from typing import Any

from django.utils.translation import gettext as _

Resolver = Callable[[list[str]], dict[str, tuple[str, str]]]

#: Source types of the movements H-04 records.
GOODS_RECEIPT = "purchases.goods_receipt"
BILL = "purchases.bill"
INVOICE_REVISION = "sales.invoice_revision"
CREDIT_NOTE = "sales.credit_note"
ADJUSTMENT = "inventory.adjustment"
TRANSFER = "inventory.transfer"
#: H-05: cost corrections (source id: the corrected movement) and landed costs (the allocation).
COST_CORRECTION = "inventory.cost_correction"
LANDED_COST = "inventory.landed_cost"
#: H-08: an assembly build (component issues, finished-goods receipt; source id: the build).
ASSEMBLY_BUILD = "inventory.assembly_build"

_resolvers: dict[str, Resolver] = {}


def register(source_type: str, resolver: Resolver) -> Resolver:
    _resolvers[source_type] = resolver
    return resolver


def _by_public_id(
    model: Any, ids: list[str], label: Callable[[Any], str], path: str
) -> dict[str, tuple[str, str]]:
    found: dict[str, tuple[str, str]] = {}
    for row in model._base_manager.filter(public_id__in=ids):
        found[str(row.public_id)] = (label(row), path.format(row=row))
    return found


def _receipts(ids: list[str]) -> dict[str, tuple[str, str]]:
    from numo9.purchases.models import GoodsReceipt

    found: dict[str, tuple[str, str]] = {}
    for row in GoodsReceipt._base_manager.filter(public_id__in=ids).select_related(
        "purchase_order"
    ):
        order = row.purchase_order
        found[str(row.public_id)] = (
            _("Receipt %(order)s") % {"order": order.number or str(order)},
            f"purchases/orders/{order.public_id}",
        )
    return found


def _bills(ids: list[str]) -> dict[str, tuple[str, str]]:
    from numo9.purchases.models import Bill

    return _by_public_id(
        Bill,
        ids,
        lambda b: _("Bill %(number)s") % {"number": b.number or b.supplier_invoice_no or "—"},
        "purchases/bills/{row.public_id}",
    )


def _revisions(ids: list[str]) -> dict[str, tuple[str, str]]:
    from numo9.sales.models import InvoiceRevision

    found: dict[str, tuple[str, str]] = {}
    for row in InvoiceRevision._base_manager.filter(public_id__in=ids).select_related("invoice"):
        found[str(row.public_id)] = (
            _("Invoice %(number)s") % {"number": row.number_display or row.invoice.number},
            f"sales/invoices/{row.invoice.public_id}",
        )
    return found


def _credit_notes(ids: list[str]) -> dict[str, tuple[str, str]]:
    from numo9.sales.models import CreditNote

    return _by_public_id(
        CreditNote,
        ids,
        lambda n: _("Credit note %(number)s") % {"number": n.number or "—"},
        "sales/credit-notes/{row.public_id}",
    )


def _documents(kind: str) -> Resolver:
    def resolve(ids: list[str]) -> dict[str, tuple[str, str]]:
        from .models import StockAdjustment, StockTransfer

        model: Any = StockAdjustment if kind == "adjustments" else StockTransfer
        return _by_public_id(model, ids, lambda d: str(d), f"inventory/{kind}/{{row.public_id}}")

    return resolve


def _corrections(ids: list[str]) -> dict[str, tuple[str, str]]:
    """A cost correction names and opens the document of the movement it corrects."""
    from .models import StockMovement

    found: dict[str, tuple[str, str]] = {}
    for target in StockMovement._base_manager.filter(public_id__in=ids):
        resolver = _resolvers.get(target.source_type)
        try:
            known = resolver([target.source_id]) if resolver and target.source_id else {}
        except (ValueError, LookupError):
            known = {}
        label, path = known.get(target.source_id, (str(target.get_type_display()), ""))
        found[str(target.public_id)] = (_("Cost correction — %(source)s") % {"source": label}, path)
    return found


def _landed_costs(ids: list[str]) -> dict[str, tuple[str, str]]:
    """A landed-cost revaluation opens the bill it came from."""
    from .models import LandedCostAllocation

    found: dict[str, tuple[str, str]] = {}
    for row in LandedCostAllocation._base_manager.filter(public_id__in=ids).select_related(
        "bill_line__document"
    ):
        bill = row.bill_line.document
        found[str(row.public_id)] = (
            _("Landed cost — bill %(number)s") % {"number": bill.number or "—"},
            f"purchases/bills/{bill.public_id}",
        )
    return found


def _builds(ids: list[str]) -> dict[str, tuple[str, str]]:
    from .assembly_models import AssemblyBuild

    return _by_public_id(
        AssemblyBuild,
        ids,
        lambda b: _("Build %(number)s") % {"number": b.number or _("Draft")},
        "inventory/builds/{row.public_id}",
    )


register(GOODS_RECEIPT, _receipts)
register(BILL, _bills)
register(INVOICE_REVISION, _revisions)
register(CREDIT_NOTE, _credit_notes)
register(ADJUSTMENT, _documents("adjustments"))
register(TRANSFER, _documents("transfers"))
register(COST_CORRECTION, _corrections)
register(LANDED_COST, _landed_costs)
register(ASSEMBLY_BUILD, _builds)


def describe(movements: Iterable[Any], organisation: Any) -> dict[tuple[str, str], dict[str, Any]]:
    wanted: dict[str, set[str]] = defaultdict(set)
    for movement in movements:
        if movement.source_type and movement.source_id:
            wanted[movement.source_type].add(movement.source_id)
    out: dict[tuple[str, str], dict[str, Any]] = {}
    base = f"/o/{organisation.public_id}/"
    for source_type, ids in wanted.items():
        resolver = _resolvers.get(source_type)
        try:
            found = resolver(sorted(ids)) if resolver is not None else {}
        except (ValueError, LookupError):  # a source id that isn't a uuid
            found = {}
        for source_id in ids:
            label, path = found.get(source_id, (source_type, ""))
            out[(source_type, source_id)] = {
                "type": source_type,
                "id": source_id,
                "label": label,
                "url": base + path if path else None,
            }
    return out
