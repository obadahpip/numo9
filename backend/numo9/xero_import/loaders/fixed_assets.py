"""Loader — fixed assets and the opening UCC by class (T-01-T42): ``stock_assets.run_assets``."""

from __future__ import annotations

from typing import Any

from ..dryrun import LoaderReport
from ..models import ExportType, ImportBatch
from .stock_assets import run_assets

NAME = "fixed_assets"
EXPORT_TYPES = (ExportType.FIXED_ASSETS,)
ORDER = 95


def run(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
    return run_assets(batch, context)
