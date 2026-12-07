"""Loader — items and their opening stock (T-01-T42): ``stock_assets.run_items``."""

from __future__ import annotations

from typing import Any

from ..dryrun import LoaderReport
from ..models import ExportType, ImportBatch
from .stock_assets import run_items

NAME = "items"
EXPORT_TYPES = (ExportType.ITEMS,)
ORDER = 30


def run(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
    return run_items(batch, context)
