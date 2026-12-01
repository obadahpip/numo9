"""Stock adjustments and transfers in the global search (H-04-T19, A-09): found by their number
(exact / prefix, like a code), reference and notes (words), and the codes of their items and
locations; each opens its editor. Drafts are found too ("Draft" in the subtitle). Inventory
product (``inventory.items.read``), permission ``inventory.stock.view``."""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from numo9.search.registry import Doc, register_dependent, register_provider


def _status(document: Any) -> str:
    from .models import StockDocumentStatus

    return str(StockDocumentStatus(document.status).label)


def _items(document: Any) -> str:
    return " ".join(
        f"{line.item.code} {line.item.name}" for line in document.lines.select_related("item")
    )


def adjustment_document(adjustment: Any) -> Doc | None:
    org = adjustment.organisation.public_id
    reason = adjustment.reason.label if adjustment.reason_id is not None else ""
    parts = [str(_("Stock adjustment")), reason, adjustment.location.name, _status(adjustment)]
    return Doc(
        title=adjustment.number or str(_("Draft stock adjustment")),
        subtitle=" · ".join(p for p in parts if p),
        code=adjustment.number,
        body=" ".join(x for x in (adjustment.reference, adjustment.notes, _items(adjustment)) if x),
        date=adjustment.date,
        url=f"/o/{org}/inventory/adjustments/{adjustment.public_id}",
        permission_key="inventory.stock.view",
        feature_key="inventory.items.read",
    )


def transfer_document(transfer: Any) -> Doc | None:
    org = transfer.organisation.public_id
    parts = [
        str(_("Stock transfer")),
        f"{transfer.from_location.code} → {transfer.to_location.code}",
        _status(transfer),
    ]
    return Doc(
        title=transfer.number or str(_("Draft stock transfer")),
        subtitle=" · ".join(parts),
        code=transfer.number,
        body=" ".join(x for x in (transfer.reference, transfer.notes, _items(transfer)) if x),
        date=transfer.date,
        url=f"/o/{org}/inventory/transfers/{transfer.public_id}",
        permission_key="inventory.stock.view",
        feature_key="inventory.items.read",
    )


def register() -> None:
    from .models import StockAdjustment, StockAdjustmentLine, StockTransfer, StockTransferLine

    register_provider(StockAdjustment, adjustment_document)
    register_provider(StockTransfer, transfer_document)
    # A line's item is part of its document's words.
    register_dependent(StockAdjustmentLine, lambda line: line.adjustment)
    register_dependent(StockTransferLine, lambda line: line.transfer)
