"""Loader — payments and allocations on invoices and credit notes (T-01-T37): ``payments``."""

from __future__ import annotations

from typing import Any

from ..dryrun import LoaderReport
from ..models import ImportBatch
from .payments import load

NAME = "receivable_payments"
EXPORT_TYPES: tuple[str, ...] = ()
ORDER = 65


def run(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
    return load(batch, context, sales=True, name=NAME)
