"""Loader — bills and supplier credits after the conversion date (T-01-T38), posted via E-02 /
E-03, supplier invoice numbers reported (not blocked) when repeated: ``documents``."""

from __future__ import annotations

from typing import Any

from ..dryrun import LoaderReport
from ..models import ExportType, ImportBatch
from .documents import load

NAME = "bills"
EXPORT_TYPES = (ExportType.BILLS,)
ORDER = 70


def run(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
    return load(batch, context, sales=False, name=NAME)
