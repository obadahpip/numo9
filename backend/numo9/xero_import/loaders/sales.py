"""Loader — sales invoices and credit notes after the conversion date (T-01-T36), posted via
D-03a / D-06: ``documents``."""

from __future__ import annotations

from typing import Any

from ..dryrun import LoaderReport
from ..models import ExportType, ImportBatch
from .documents import load

NAME = "sales_invoices"
EXPORT_TYPES = (ExportType.SALES_INVOICES,)
ORDER = 60


def run(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
    return load(batch, context, sales=True, name=NAME)
