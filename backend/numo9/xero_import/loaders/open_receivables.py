"""Loader — open AR at the conversion date by document (T-01-T34): ``open_documents``."""

from __future__ import annotations

from typing import Any

from ..dryrun import LoaderReport
from ..models import ExportType, ImportBatch
from .open_documents import _run

NAME = "open_receivables"
EXPORT_TYPES = (ExportType.AGED_RECEIVABLES,)
ORDER = 50


def run(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
    return _run(batch, context, receivables=True)
