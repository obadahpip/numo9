"""Books for the EOQ tests (H-11): the H-04 stock books (Ontario chart, owner, Main and Montréal
Store, chair costed at 5.00) with EOQ parameters and a preferred supplier."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from numo9.inventory.models import EoqParameters, HoldingMode
from numo9.items.models import ItemSupplier
from numo9.tenancy.context import org_context
from tests.contact_helpers import contact

D = Decimal

#: The default Wilson fixture of the phase plan (H-11-T09): D 1200, S 50, H 2 → EOQ 244.95 → 245.
WILSON: dict[str, Any] = {
    "annual_demand": D(1200),
    "ordering_cost": D(50),
    "holding_mode": HoldingMode.AMOUNT,
    "holding_cost": D(2),
    "demand_sigma": D(3),
    "lead_time_days": 9,
    "service_level": D(95),
}


def eoq_params(books: dict[str, Any], item: str = "chair", **fields: Any) -> EoqParameters:
    values = {**WILSON, **fields}
    with org_context(books["org"]):
        made = EoqParameters(organisation=books["org"], item=books[item], **values)
        made.save()
        return made


def preferred(books: dict[str, Any], item: str = "chair", **fields: Any) -> ItemSupplier:
    if "cedar" not in books:
        books["cedar"] = contact(books["org"], "Cedar Supply Co.", roles=["supplier"])
    values: dict[str, Any] = {"preferred": True, "currency": "CAD", **fields}
    with org_context(books["org"]):
        link = ItemSupplier(
            organisation=books["org"], item=books[item], supplier=books["cedar"], **values
        )
        link.save()
        return link
