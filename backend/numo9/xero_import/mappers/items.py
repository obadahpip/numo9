"""Item mapper (T-01-T22): Xero items → H-01 items with opening stock at the conversion date.

For every item row:

- code, name, purchase and sale descriptions and prices;
- **accounts** — Xero's account codes through the chart mapping (T-01-T15 / T16: renumbered
  codes follow); a **tracked** item (Xero gives it an inventory asset account) gets the
  organisation's Inventory account — the account the chart mapping makes an Inventory account
  (REFINED's 1500 once retyped) when the row names none or names one that isn't — and its cost
  of goods sold account;
- **tax** — each tax rate name through the tax-code mapper (T-01-T19), the version valid at the
  conversion date;
- **opening stock** — tracked items only: quantity on hand and total value from the Items export
  at the conversion date, unit cost = value / quantity (to 4 decimals); a service or untracked
  item **never** carries stock, even when Xero shows a quantity (noted);
- archived items are imported archived.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.ledger.models import AccountSubtype as S

from ..decisions import propose
from ..models import DecisionKind, ExportType, ImportBatch
from .base import parsed_rows
from .coa import AccountMapping
from .taxcodes import TaxMapping, code_for_date, map_rate

ZERO = Decimal("0")
FOUR = Decimal("0.0001")


@dataclass
class ItemProposal:
    code: str
    name: str
    tracked: bool
    purchase_description: str = ""
    purchase_price: str = ""
    purchase_account: str = ""
    purchase_tax: str = ""
    sales_description: str = ""
    sales_price: str = ""
    sales_account: str = ""
    sales_tax: str = ""
    inventory_account: str = ""
    cogs_account: str = ""
    opening_quantity: str = "0"
    opening_value: str = "0.00"
    unit_cost: str = ""
    status: str = "active"
    reasons: list[str] = field(default_factory=list)

    def as_suggestion(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("reasons")
        return data


def _code_map(mappings: Iterable[AccountMapping]) -> tuple[dict[str, str], str]:
    codes = {m.xero_code: m.code for m in mappings}
    inventory = next((m.code for m in mappings if m.subtype == S.INVENTORY), "")
    return codes, inventory


def _tax(name: str, tax_maps: Mapping[str, TaxMapping], day: dt.date, side: str) -> str:
    if not name:
        return ""
    mapping = tax_maps.get(name.casefold()) or map_rate(
        {"name": name, "total_rate": _rate_of(name)}
    )
    version = code_for_date(mapping, day, side)
    if version is not None:
        return version.code
    return mapping.suggestion.get(side, "")


def _rate_of(name: str) -> str:

    found = re.search(r"\((\d+(?:\.\d+)?)%\)\s*$", name)
    return found.group(1) if found else "0"


def map_item(
    row: Mapping[str, Any],
    mappings: list[AccountMapping],
    tax_maps: Mapping[str, TaxMapping],
    conversion_date: dt.date,
) -> ItemProposal:
    codes, inventory = _code_map(mappings)
    tracked = bool(row.get("inventory_account"))
    proposal = ItemProposal(
        code=str(row.get("code")),
        name=str(row.get("name") or row.get("sales_description") or row.get("code")),
        tracked=tracked,
        purchase_description=str(row.get("purchase_description") or ""),
        purchase_price=str(row.get("purchase_price") or ""),
        purchase_account=codes.get(str(row.get("purchase_account") or ""), ""),
        purchase_tax=_tax(
            str(row.get("purchase_tax") or ""), tax_maps, conversion_date, "purchase"
        ),
        sales_description=str(row.get("sales_description") or ""),
        sales_price=str(row.get("sales_price") or ""),
        sales_account=codes.get(str(row.get("sales_account") or ""), ""),
        sales_tax=_tax(str(row.get("sales_tax") or ""), tax_maps, conversion_date, "sales"),
        status="archived" if row.get("status") == "archived" else "active",
    )
    quantity = Decimal(str(row.get("quantity") or "0"))
    value = Decimal(str(row.get("total_value") or "0"))
    if tracked:
        named = codes.get(str(row.get("inventory_account")), "")
        named_mapping = next((m for m in mappings if m.code == named), None)
        if named_mapping is not None and named_mapping.subtype == S.INVENTORY:
            proposal.inventory_account = named
        else:
            proposal.inventory_account = inventory
            proposal.reasons.append(
                _("Tracked in Xero: stock is kept on the Inventory account %(code)s.")
                % {"code": inventory or "—"}
            )
        proposal.cogs_account = codes.get(str(row.get("cogs_account") or ""), "")
        proposal.opening_quantity = format(quantity, "f")
        proposal.opening_value = format(value, "f")
        if quantity:
            proposal.unit_cost = format((value / quantity).quantize(FOUR), "f")
        proposal.reasons.append(
            _("Opening stock at %(date)s: %(qty)s on hand worth %(value)s, as in Xero.")
            % {
                "date": conversion_date.isoformat(),
                "qty": format(quantity, "f"),
                "value": format(value, "f"),
            }
        )
    elif quantity or value:
        proposal.reasons.append(
            _(
                "Not tracked in Xero: a service or untracked item never carries stock — the "
                "quantity %(qty)s is not imported."
            )
            % {"qty": format(quantity, "f")}
        )
    return proposal


def map_items(
    rows: Iterable[Mapping[str, Any]],
    mappings: list[AccountMapping],
    tax_maps: Mapping[str, TaxMapping],
    conversion_date: dt.date,
) -> list[ItemProposal]:
    return [map_item(row, mappings, tax_maps, conversion_date) for row in rows]


def propose_items(
    batch: ImportBatch, mappings: list[AccountMapping], tax_maps: Mapping[str, TaxMapping]
) -> list[ItemProposal]:
    proposals = map_items(
        parsed_rows(batch, ExportType.ITEMS), mappings, tax_maps, batch.conversion_date
    )
    for p in proposals:
        propose(batch, DecisionKind.ITEM, p.code, p.as_suggestion(), " ".join(p.reasons))
    return proposals
