"""Checking an uploaded file (T-01-T09 … T11): read it, record how, return its preview.

``inspect_upload(file, data)`` runs the dialect detector (T-01-T09) on the stored bytes and saves
on the ``ImportFile`` what it found — encoding, delimiter, sheet, header row, row count — then
returns the card the wizard shows (``file_check``): those values, the title rows skipped, the
headers and the first 20 rows. A file that can't be read keeps its record with the reason
(``error`` in the card) so the person sees which file to export again.
"""

from __future__ import annotations

from typing import Any

from numo9.imports.parser import ImportFileError

from .dialect import Inspection, inspect
from .models import ImportFile

#: Fields of ImportFile that inspection writes.
INSPECTED_FIELDS = ("encoding", "delimiter", "sheet", "header_row", "row_count")


def apply_inspection(file: ImportFile, found: Inspection) -> None:
    file.encoding = found.encoding
    file.delimiter = found.delimiter
    file.sheet = found.sheet if found.format == "xlsx" else ""
    file.header_row = found.header_row
    file.row_count = found.row_count
    file.save(update_fields=[*INSPECTED_FIELDS, "updated_at"])


def file_check(found: Inspection) -> dict[str, Any]:
    return {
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
        found = inspect(data, file.name, sheet=sheet)
    except ImportFileError as error:
        return {"error": {"code": error.code, "detail": " ".join(error.messages)}}
    apply_inspection(file, found)
    return file_check(found)
