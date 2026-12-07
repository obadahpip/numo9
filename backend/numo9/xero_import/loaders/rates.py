"""A Xero tax rate with no decision in the batch (no tax rates list uploaded): mapped from its
name the way the tax-code mapper maps a listed rate (T-01-T19) — "ON HST 13% on Sales (13%)" →
its total rate from the name, its taxes and province from the words."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from numo9.tax.defaults import home_province
from numo9.tenancy.context import current_org

_RATE = re.compile(r"\((\d+(?:\.\d+)?)\s*%\)\s*$")


def fallback(name: str) -> dict[str, Any] | None:
    from ..mappers.taxcodes import map_rate

    found = _RATE.search(name)
    total = Decimal(found.group(1)) if found else Decimal("0")
    organisation = current_org()
    province = (home_province(organisation) if organisation is not None else "") or "ON"
    return map_rate({"name": name, "total_rate": format(total, "f")}, province).as_suggestion()
