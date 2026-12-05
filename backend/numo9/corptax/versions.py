"""Versions of the corporate tax computation (G-08-T11 fills this in)."""

from __future__ import annotations

from typing import Any


def mark_stale(organisation: Any, tax_year: int, reason: str) -> None:
    """Mark the year's computation out of date (G-08-T11)."""
    return None
