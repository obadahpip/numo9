"""Import audit report (T-01-T50, gap #37): every record the batch created or changed, with the
source file and row it came from and the values before / after — on screen and as CSV, XLSX or
PDF with exactly the screen's rows.

``audit_rows(batch, action=…, record_type=…)`` reads the audit log (A-04): the events the import
wrote carry ``import_batch`` (``loaders.common.attributed`` / the orchestrator's audit batches),
so the report is what really happened, not a reconstruction. One row per event of a record
(created, updated, posted…; the audit batches' own summary lines are left out): when, action,
record type, record, source file and row (when the event came from one row), and the changes
as ``field: before → after``. ``action`` filters ``created`` / ``updated`` / ``other``;
``record_type`` the model (``sales.Invoice``…). ``export(…)`` writes the same rows.
"""

from __future__ import annotations

import csv
import io
from dataclasses import astuple, dataclass
from typing import Any

from django.utils.translation import gettext as _

from numo9.audit.models import AuditEvent
from numo9.documents.pdf import render_pdf

from .models import ImportBatch

SUMMARY = "audit.batch"


@dataclass(frozen=True)
class AuditRow:
    when: str
    action: str
    record_type: str
    record: str
    file: str
    row: str
    changes: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "when": self.when,
            "action": self.action,
            "record_type": self.record_type,
            "record": self.record,
            "file": self.file,
            "row": self.row,
            "changes": self.changes,
        }


def headers() -> list[str]:
    return [
        str(_("When")),
        str(_("Action")),
        str(_("Record type")),
        str(_("Record")),
        str(_("Source file")),
        str(_("Source row")),
        str(_("Before → after")),
    ]


def _plain(value: Any) -> str:
    if value in (None, ""):
        return "—"
    if isinstance(value, dict):
        return str(value.get("label") or value.get("id") or value)
    return str(value)


def changes_text(changes: dict[str, Any]) -> str:
    parts = []
    for field, pair in sorted((changes or {}).items()):
        if isinstance(pair, list | tuple) and len(pair) == 2:
            parts.append(f"{field}: {_plain(pair[0])} → {_plain(pair[1])}")
    return "; ".join(parts)


def kind_of(action: str) -> str:
    if action.endswith(".created"):
        return "created"
    if action.endswith(".updated"):
        return "updated"
    return "other"


def audit_rows(batch: ImportBatch, *, action: str = "", record_type: str = "") -> list[AuditRow]:
    events = (
        AuditEvent.objects.filter(
            organisation=batch.organisation, meta__import_batch=str(batch.public_id)
        )
        .exclude(action=SUMMARY)
        .order_by("created_at", "id")
    )
    if record_type:
        events = events.filter(object_type=record_type)
    rows = []
    for event in events.iterator(2000):
        if action and kind_of(event.action) != action:
            continue
        meta = event.meta or {}
        rows.append(
            AuditRow(
                event.created_at.isoformat(timespec="seconds"),
                event.action,
                event.object_type,
                event.object_label or event.object_id,
                str(meta.get("import_file") or ""),
                str(meta.get("import_row") or ""),
                changes_text(event.changes or {}),
            )
        )
    return rows


def export(
    batch: ImportBatch, file_type: str, *, action: str = "", record_type: str = ""
) -> tuple[bytes, str, str]:
    rows = [list(astuple(r)) for r in audit_rows(batch, action=action, record_type=record_type)]
    name = f"import-audit-{batch.conversion_date.isoformat()}"
    if file_type == "xlsx":
        from openpyxl import Workbook

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = str(_("Import audit"))[:31]
        sheet.append(headers())
        for row in rows:
            sheet.append([str(cell) for cell in row])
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
                "title": str(_("Import audit report")),
                "summary": [
                    (str(_("Conversion date")), batch.conversion_date.isoformat()),
                    (str(_("Records")), str(len(rows))),
                ],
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
