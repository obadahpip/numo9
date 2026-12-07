"""Checking an uploaded file (T-01-T09 … T11): read it, record how, return its preview.

``inspect_upload(file, data)`` runs the dialect detector (T-01-T09, the XLSX sheet picked by the
best signature score) and the export-type detector (T-01-T10) on the bytes and saves on the
``ImportFile`` what they found — export type, date format (T-01-T11, from the date columns),
encoding, delimiter, sheet, header row, row count —
then returns the card the wizard shows (``file_check``): the detection (type, score, columns
matched, required fields missing, suggestions for an unknown file), those values, the title rows
skipped, the headers and the first 20 rows. A file that can't be read keeps its record with the
reason (``error`` in the card) so the person sees which file to export again.
"""

from __future__ import annotations

from typing import Any

from numo9.imports.parser import ImportFileError

from .dates import DateDecision, detect_format
from .dialect import Inspection, inspect
from .models import ImportFile
from .signatures import Detection, detect_type, sheet_score

#: Fields of ImportFile that inspection writes.
INSPECTED_FIELDS = (
    "encoding",
    "delimiter",
    "sheet",
    "header_row",
    "row_count",
    "export_type",
    "date_format",
    "columns",
)
#: Rows read to tell look-alike exports apart by their values (T-01-T10).
SAMPLE_ROWS = 50
#: Field keys holding dates, whatever the export type (T-01-T11).
DATE_FIELDS = frozenset({"date", "due_date", "purchase_date", "depreciation_start", "posted_on"})


def detect(found: Inspection) -> Detection:
    sample = [cells for _number, cells in found.records()[:SAMPLE_ROWS]]
    return detect_type(found.headers, found.title_rows, sample)


def date_values(found: Inspection, columns: dict[str, str]) -> list[tuple[int, str]]:
    """``(row, value)`` of every date column, row by row (T-01-T11)."""
    headers = [header for header, key in columns.items() if key in DATE_FIELDS]
    return [(number, cells[h]) for number, cells in found.records() for h in headers]


def decide_dates(found: Inspection, detection: Detection) -> DateDecision | None:
    values = date_values(found, detection.columns)
    return detect_format(values) if values else None


def apply_inspection(
    file: ImportFile, found: Inspection, detection: Detection, dates: DateDecision | None
) -> None:
    file.export_type = detection.export_type
    # The exact matches are the starting mapping (T-01-T12); unknown files are mapped by hand.
    file.columns = (
        {header: detection.columns.get(header, "") for header in found.headers}
        if detection.export_type != "unknown"
        else {}
    )
    file.date_format = dates.format if dates is not None else ""
    file.encoding = found.encoding
    file.delimiter = found.delimiter
    file.sheet = found.sheet if found.format == "xlsx" else ""
    file.header_row = found.header_row
    file.row_count = found.row_count
    file.save(update_fields=[*INSPECTED_FIELDS, "updated_at"])


def file_check(
    found: Inspection, detection: Detection, dates: DateDecision | None
) -> dict[str, Any]:
    return {
        "detection": detection.as_dict(),
        "dates": dates.as_dict() if dates is not None else None,
        "format": found.format,
        "encoding": found.encoding,
        "bom": found.bom,
        "delimiter": found.delimiter,
        "sheets": list(found.sheets),
        "sheet": found.sheet,
        "header_row": found.header_row,
        "title_rows": list(found.title_rows),
        "headers": list(found.headers),
        "row_count": found.row_count,
        "preview": found.preview(),
    }


def inspect_upload(file: ImportFile, data: bytes, *, sheet: str | None = None) -> dict[str, Any]:
    try:
        found = inspect(data, file.name, sheet=sheet, score_sheet=sheet_score)
    except ImportFileError as error:
        return {"error": {"code": error.code, "detail": " ".join(error.messages)}}
    detection = detect(found)
    dates = decide_dates(found, detection)
    apply_inspection(file, found, detection, dates)
    return file_check(found, detection, dates)
