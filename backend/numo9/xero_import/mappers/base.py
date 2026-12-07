"""What the mappers read: a batch's parsed rows of one export type (T-01-T15 … T23)."""

from __future__ import annotations

from typing import Any

from ..models import ImportBatch, ImportFile, ImportRow, RowStatus

USABLE = (RowStatus.OK, RowStatus.WARNING)


def parsed_rows(batch: ImportBatch, export_type: str) -> list[dict[str, Any]]:
    """The usable rows of the batch's files of ``export_type``, in file and row order, each its
    parsed values plus ``_file`` / ``_row`` (where it came from, for reasons and drill-down)."""
    rows: list[dict[str, Any]] = []
    files = ImportFile.objects.filter(
        batch=batch, export_type=export_type, deleted_at__isnull=True
    ).order_by("created_at")
    for file in files:
        for row in ImportRow.objects.filter(
            batch_id=batch.pk, file=file, status__in=USABLE
        ).order_by("row_no"):
            rows.append({**row.parsed, "_file": file.name, "_row": row.row_no})
    return rows
