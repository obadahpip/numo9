"""Loader — open AP at the conversion date by document (T-01-T35): ``open_documents``."""

from __future__ import annotations

from typing import Any

from ..dryrun import LoaderReport
from ..models import ExportType, ImportBatch
from .open_documents import _run

NAME = "open_payables"
EXPORT_TYPES = (ExportType.AGED_PAYABLES,)
ORDER = 55


def run(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
    return _run(batch, context, receivables=False)
