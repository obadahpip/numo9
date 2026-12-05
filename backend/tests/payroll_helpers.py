"""Shared helpers of the payroll tests (N-12, N-01)."""

from __future__ import annotations

import datetime as dt
import hashlib
from typing import Any

from numo9.payroll.models import PayrollEdition, SourceFormat


def make_edition(**kwargs: Any) -> PayrollEdition:
    """A draft edition with a unique checksum (no figures)."""
    name = kwargs.pop("name", "T4127 January 2026")
    values: dict[str, Any] = {
        "tax_year": 2026,
        "effective_from": dt.date(2026, 1, 1),
        "source_format": SourceFormat.JSON,
        "source_name": "edition.json",
        "checksum": hashlib.sha256(
            f"{name}-{PayrollEdition._base_manager.count()}-{kwargs}".encode()
        ).hexdigest(),
        **kwargs,
    }
    edition = PayrollEdition(name=name, **values)
    edition.save()
    return edition
