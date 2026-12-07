"""Loader — bill payments and allocations (T-01-T39): ``payments`` on the payables side."""

from __future__ import annotations

from typing import Any

from ..dryrun import LoaderReport
from ..models import ImportBatch
from .payments import load

NAME = "payable_payments"
EXPORT_TYPES: tuple[str, ...] = ()
ORDER = 75


def run(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
    return load(batch, context, sales=False, name=NAME)
