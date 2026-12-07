"""XLSX / PDF export of the UAT sheet with its evidence index (T-02-T05).

``GET /api/v1/platform/uat/runs/<id>/export/<xlsx|pdf>`` with the screen's filters writes the
rows the screen shows, in the same order (``numo9.uat.api.filtered_rows``) — "export equals
screen" — for the acceptance package:

- **Sheet** — component, ref, criterion, result (+ blocked reason), tester, tested at, defect
  link, evidence numbers (``E-001``…), notes, script;
- **Evidence index** — every piece of evidence of those rows, numbered in sheet order: number,
  row, kind, file name / link / text, SHA-256 of a file, who added it and when;
- **Sign-off** — run, phase, environment, delivery date and deemed-acceptance date (Agreement
  7.4), progress, decision, typed name of the signatory, who signed and when, minor defects
  (7.5). The PDF prints the signature block (or empty signature lines while unsigned).

Every export is audited (``uat.run.exported``: format, row count, filters).
"""

from __future__ import annotations

import io
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from django.utils import timezone, translation
from django.utils.translation import gettext as _

from numo9.documents.formatting import format_date, format_datetime

from .models import BlockedReason, RowStatus, RunStatus, UATEvidence, UATRow, UATRun
from .services import deemed_acceptance_on, progress

FORMATS = ("xlsx", "pdf")
CONTENT_TYPES = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}
TIME_ZONE = "America/Toronto"


@dataclass(frozen=True)
class IndexedEvidence:
    number: str
    ref: str
    item: UATEvidence


def evidence_index(rows: Iterable[UATRow]) -> list[IndexedEvidence]:
    numbered: list[IndexedEvidence] = []
    for row in rows:
        for item in row.evidence.all():
            numbered.append(IndexedEvidence(f"E-{len(numbered) + 1:03d}", row.ref, item))
    return numbered


def _when(value: Any, locale: str) -> str:
    if value is None:
        return ""
    import zoneinfo

    return format_datetime(value.astimezone(zoneinfo.ZoneInfo(TIME_ZONE)), locale, "24h")


def _status(row: UATRow) -> str:
    label = str(RowStatus(row.status).label)
    if row.status == RowStatus.BLOCKED and row.blocked_reason:
        label = f"{label} — {BlockedReason(row.blocked_reason).label}"
    return label


def _evidence_text(item: UATEvidence) -> str:
    return item.filename or item.url or item.text


def sheet_rows(rows: list[UATRow], index: list[IndexedEvidence], locale: str) -> list[list[str]]:
    numbers: dict[str, list[str]] = {}
    for entry in index:
        numbers.setdefault(entry.ref, []).append(entry.number)
    return [
        [
            row.component,
            row.ref,
            row.criterion,
            _status(row),
            row.tester.name or row.tester.email if row.tester else "",
            _when(row.tested_at, locale),
            row.defect_url,
            ", ".join(numbers.get(row.ref, [])),
            row.notes,
            row.script_ref,
        ]
        for row in rows
    ]


def sheet_headers() -> list[str]:
    return [
        _("Component"),
        _("Ref"),
        _("Criterion"),
        _("Result"),
        _("Tester"),
        _("Tested at"),
        _("Defect link"),
        _("Evidence"),
        _("Notes"),
        _("Script"),
    ]


def index_headers() -> list[str]:
    return [
        _("Evidence"),
        _("Ref"),
        _("Kind"),
        _("File, link or text"),
        _("SHA-256"),
        _("Added by"),
        _("Added at"),
    ]


def index_rows(index: list[IndexedEvidence], locale: str) -> list[list[str]]:
    from .models import EvidenceKind

    return [
        [
            entry.number,
            entry.ref,
            str(EvidenceKind(entry.item.kind).label),
            _evidence_text(entry.item),
            entry.item.sha256,
            (entry.item.created_by.name or entry.item.created_by.email)
            if entry.item.created_by
            else "",
            _when(entry.item.created_at, locale),
        ]
        for entry in index
    ]


def signoff(run: UATRun, rows: list[UATRow], locale: str) -> list[tuple[str, str]]:
    counts = progress(run.rows.all())
    deemed = deemed_acceptance_on(run)
    return [
        (_("UAT run"), run.name),
        (_("Phase"), str(run.phase)),
        (_("Environment"), run.get_environment_display()),
        (_("Delivered on"), format_date(run.delivered_at, locale) if run.delivered_at else ""),
        (_("Deemed accepted on (no response)"), format_date(deemed, locale) if deemed else ""),
        (
            _("Rows"),
            _(
                "%(total)s rows: %(passed)s passed, %(failed)s failed, %(blocked)s blocked, "
                "%(todo)s not started"
            )
            % {**counts, "todo": counts["not_started"]},
        ),
        (_("Rows in this export"), str(len(rows))),
        (_("Decision"), str(RunStatus(run.status).label)),
        (_("Signed by (typed name)"), run.signed_name),
        (_("Signed by (user)"), (run.signed_by.email if run.signed_by else "")),
        (_("Signed at"), _when(run.signed_at, locale)),
        (_("Minor defects agreed"), run.minor_defects),
    ]


def write_xlsx(run: UATRun, rows: list[UATRow], locale: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    with translation.override(locale):
        index = evidence_index(rows)
        book = Workbook()
        book.remove(book.worksheets[0])
        sheet = book.create_sheet(_("Sheet")[:31])
        bold = Font(bold=True)
        sheet.append(sheet_headers())
        for cell in sheet[1]:
            cell.font = bold
        for values in sheet_rows(rows, index, locale):
            sheet.append(values)
        for column, width in zip(
            "ABCDEFGHIJ", (10, 12, 60, 22, 20, 18, 40, 14, 40, 40), strict=True
        ):
            sheet.column_dimensions[column].width = width
        for line in sheet.iter_rows(min_row=2, min_col=3, max_col=3):
            for cell in line:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
        sheet.freeze_panes = "C2"

        evidence = book.create_sheet(_("Evidence index")[:31])
        evidence.append(index_headers())
        for cell in evidence[1]:
            cell.font = bold
        for values in index_rows(index, locale):
            evidence.append(values)

        sign = book.create_sheet(_("Sign-off")[:31])
        for label, value in signoff(run, rows, locale):
            sign.append([label, value])
            sign.cell(row=sign.max_row, column=1).font = bold
        sign.column_dimensions["A"].width = 34
        sign.column_dimensions["B"].width = 80
        out = io.BytesIO()
        book.save(out)
    return out.getvalue()


def write_pdf(run: UATRun, rows: list[UATRow], locale: str) -> bytes:
    from numo9.documents.pdf import render_pdf

    with translation.override(locale):
        index = evidence_index(rows)
        groups: list[dict[str, Any]] = []
        for row, values in zip(rows, sheet_rows(rows, index, locale), strict=True):
            if not groups or groups[-1]["component"] != row.component:
                groups.append({"component": row.component, "rows": []})
            groups[-1]["rows"].append(values)
        context = {
            "issuer": {"legal_name": run.name},
            "run": run,
            "groups": groups,
            "headers": sheet_headers(),
            "index": index_rows(index, locale),
            "index_headers": index_headers(),
            "signoff": signoff(run, rows, locale),
            "signed": run.status in (RunStatus.SIGNED, RunStatus.ACCEPTED_MINOR),
            "signed_at": _when(run.signed_at, locale),
            "generated": _when(timezone.now(), locale),
        }
        return render_pdf("uat/sheet.html", context, locale=locale)
