"""Helpers for the corporate tax tests (G-08)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from numo9.tenancy.models import Organisation


def profile(
    org: Organisation, allocations: list[tuple[str, str]] | None = None, **values: Any
) -> Any:
    """Save the organisation's tax profile (percent values as strings)."""
    from numo9.corptax.profile import save_profile

    cleaned = {
        key: Decimal(str(value)) if key.startswith("business_limit") else value
        for key, value in values.items()
    }
    pairs = None if allocations is None else [(p, Decimal(v)) for p, v in allocations]
    return save_profile(org, cleaned, pairs)
