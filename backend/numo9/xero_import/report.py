"""Dry-run report rows and exports (T-01-T30): the table the screen shows and the same rows as
CSV, XLSX or PDF ("export equals screen").

``report_rows(batch, export_type=…, action=…)`` → one row per source row of the batch: file, row
number, export type, the record it is about (number, code or name), the planned action (create /
update / skip / reject, the dry run's rules) and the reason (the row's messages). Filters are the
screen's; ``page(…)`` slices it for the virtualised table and ``export(…)`` writes it.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterator
from dataclasses import astuple, dataclass
from typing import Any

from django.utils.translation import gettext as _

from numo9.documents.pdf import render_pdf

from .dryrun import SOURCE_KEYS
from .models import ExternalRef, ImportBatch, ImportFile, ImportRow, RowStatus

LABEL_KEYS = ("number", "code", "name", "journal_number", "account", "transaction", "description")


@dataclass(frozen=True)
class ReportRow:
    file: str
    row: int
    export_type: str
    record: str
    action: str
    reason: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "file": self.file,
            "row": self.row,
            "export_type": self.export_type,
            "record": self.record,
            "action": self.action,
            "reason": self.reason,
        }


def headers() -> list[str]:
    return [
        str(_("File")),
        str(_("Row")),
        str(_("Type")),
        str(_("Record")),
        str(_("Action")),
        str(_("Reason")),
    ]


def report_rows(
    batch: ImportBatch, *, export_type: str = "", action: str = ""
) -> Iterator[ReportRow]:
    files = ImportFile.objects.filter(batch=batch, deleted_at__isnull=True).order_by("created_at")
    if export_type:
        files = files.filter(export_type=export_type)
    for file in files:
        key, ref_type = SOURCE_KEYS.get(file.export_type, ("", ""))
        known = (
            set(
                ExternalRef.objects.filter(external_type=ref_type).values_list(
                    "external_id", flat=True
                )
            )
            if key
            else set()
        )
        for row in (
            ImportRow.objects.filter(batch_id=batch.pk, file=file).order_by("row_no").iterator(2000)
        ):
            if row.status == RowStatus.REJECTED:
                planned = "reject"
            elif row.status == RowStatus.SKIPPED:
                planned = "skip"
            else:
                source = str(row.parsed.get(key, "")).strip().lower() if key else ""
                planned = "update" if source and source in known else "create"
            if action and planned != action:
                continue
            record = next((str(row.parsed[k]) for k in LABEL_KEYS if row.parsed.get(k)), "")
            reason = "; ".join(m.get("message", "") for m in row.messages)
            yield ReportRow(file.name, row.row_no, file.export_type, record, planned, reason)


def page(
    batch: ImportBatch,
    *,
    export_type: str = "",
    action: str = "",
    offset: int = 0,
    limit: int = 200,
) -> tuple[list[ReportRow], int]:
    rows = list(report_rows(batch, export_type=export_type, action=action))
    return rows[offset : offset + limit], len(rows)


def _summary(batch: ImportBatch) -> list[tuple[str, str]]:
    report = batch.stats.get("dry_run") or {}
    counts = report.get("counts", {})
    tb = report.get("projected_tb", {})
    return [
        (str(_("Would create")), str(counts.get("create", 0))),
        (str(_("Would update")), str(counts.get("update", 0))),
        (str(_("Skipped")), str(counts.get("skip", 0))),
        (str(_("Rejected")), str(counts.get("reject", 0))),
        (str(_("Trial balance difference")), str(tb.get("difference", "0.00"))),
    ]


def export(
    batch: ImportBatch, file_type: str, *, export_type: str = "", action: str = ""
) -> tuple[bytes, str, str]:
    """(content, MIME type, file name) — the filtered rows in ``file_type`` (csv, xlsx, pdf)."""
    rows = [list(astuple(r)) for r in report_rows(batch, export_type=export_type, action=action)]
    name = f"dry-run-{batch.conversion_date.isoformat()}"
    if file_type == "xlsx":
        from openpyxl import Workbook

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = str(_("Dry run"))[:31]
        sheet.append(headers())
        for row in rows:
            sheet.append([str(cell) if i != 1 else cell for i, cell in enumerate(row)])
        buffer = io.BytesIO()
        workbook.save(buffer)
        return (
            buffer.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"{name}.xlsx",
        )
    if file_type == "pdf":
        content = render_pdf(
            "xero_import/dry_run.html",
            {
                "title": str(_("Dry run report")),
                "summary": _summary(batch),
                "headers": headers(),
                "rows": rows,
            },
        )
        return content, "application/pdf", f"{name}.pdf"
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\r\n")
    writer.writerow(headers())
    writer.writerows(rows)
    return text.getvalue().encode("utf-8-sig"), "text/csv", f"{name}.csv"
