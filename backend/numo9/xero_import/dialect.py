"""Encoding and dialect detection with a 20-row preview (T-01-T09).

``inspect(data, filename, sheet=None)`` reads an uploaded export with the B-03 parser
(``numo9.imports.parser.parse_file`` — encoding by BOM, strict UTF-8 or charset-normalizer among
the Western code pages; delimiter sniffed among ``,`` ``;`` tab ``|``; XLSX values only, hidden
sheets skipped, zip-bomb checks) with the importer's limits (100 MB, 1,000,000 rows) and adds
what Xero's exports need:

- **BOM** — reported (``bom``) and stripped (the parser decodes ``utf-8-sig``);
- **header row** — Xero's reports (trial balance, aged receivables / payables, account
  transactions) start with title rows ("Trial Balance", the organisation, "As at …") above the
  columns. The header is the first row, among the first ``HEADER_SCAN`` rows, that has at least
  ``min(3, widest row)`` filled cells, none of them a number or a date; the rows above it are
  ``title_rows``. A plain export's header is its first row;
- **sheet pick** — an XLSX with several visible worksheets: the requested sheet, else the one
  ``score_sheet`` ranks first (the export-type detector plugs its signature score in, T-01-T10),
  else the sheet with the most data rows;
- **preview** — the first ``PREVIEW_ROWS`` data rows as ``{header: cell}`` with their file row
  numbers.

Unreadable files raise the parser's ``ImportFileError`` (stable ``imports.file.*`` codes).
"""

from __future__ import annotations

import codecs
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from django.utils.translation import gettext as _

from numo9.imports.parser import ImportFileError, Row, Sheet, column_letter, parse_file

from .uploads import IMPORT_SIZE_CEILING

PREVIEW_ROWS = 20
HEADER_SCAN = 15
MAX_IMPORT_ROWS = 1_000_000
_NUMBER = re.compile(r"^[-+(]?[$€£]?\s?\d[\d,  .]*\)?%?$")
_DATE = re.compile(
    r"^(\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}|\d{1,2}\s+[A-Za-zéû]{3,9}\.?\s+\d{2,4})(T[\d:]+)?$"
)

SheetScorer = Callable[[Sequence[str]], float]


@dataclass(frozen=True)
class Inspection:
    filename: str
    format: str  # csv | xlsx
    encoding: str  # "" for XLSX
    bom: bool
    delimiter: str  # "" for XLSX
    sheets: tuple[str, ...]
    sheet: str
    header_row: int  # row number in the file (1-based)
    title_rows: tuple[str, ...]
    headers: tuple[str, ...]
    rows: tuple[Row, ...] = field(repr=False)

    @property
    def row_count(self) -> int:
        return len(self.rows)

    def preview(self, count: int = PREVIEW_ROWS) -> list[dict[str, object]]:
        return [
            {"row": row.number, "cells": dict(zip(self.headers, row.cells, strict=True))}
            for row in self.rows[:count]
        ]

    def records(self) -> list[tuple[int, dict[str, str]]]:
        return [(row.number, dict(zip(self.headers, row.cells, strict=True))) for row in self.rows]


def has_bom(data: bytes) -> bool:
    return data.startswith((codecs.BOM_UTF8, codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE))


def _is_value(cell: str) -> bool:
    text = cell.strip()
    return bool(_NUMBER.match(text) or _DATE.match(text))


def is_header(cells: Sequence[str], widest: int) -> bool:
    filled = [c for c in cells if c.strip()]
    return len(filled) >= min(3, max(widest, 1)) and not any(_is_value(c) for c in filled)


def _all_rows(sheet: Sheet) -> list[Row]:
    """The parser's header row back as cells (its "Column F" names for empty headers blanked),
    then the data rows: the header may be further down."""
    first = tuple(
        "" if name == str(_("Column %(letter)s") % {"letter": column_letter(i)}) else name
        for i, name in enumerate(sheet.headers)
    )
    return [Row(sheet.header_row, first), *sheet.rows]


def _headers(cells: Sequence[str]) -> tuple[str, ...]:
    width = len(cells)
    while width and not cells[width - 1].strip():
        width -= 1
    names: list[str] = []
    seen: set[str] = set()
    for index in range(width):
        name = cells[index].strip() or str(
            _("Column %(letter)s") % {"letter": column_letter(index)}
        )
        if name.casefold() in seen:
            raise ImportFileError(
                _("Two columns are named “%(header)s”. Give each column its own name.")
                % {"header": name},
                code="imports.file.duplicate_header",
            )
        seen.add(name.casefold())
        names.append(name)
    return tuple(names)


def locate_header(sheet: Sheet) -> tuple[int, tuple[str, ...], tuple[str, ...], list[Row]]:
    """(header row number, headers, title rows, data rows) of a sheet."""
    rows = _all_rows(sheet)
    widest = max((sum(1 for c in r.cells if c.strip()) for r in rows[:HEADER_SCAN]), default=0)
    index = next(
        (i for i, r in enumerate(rows[:HEADER_SCAN]) if is_header(r.cells, widest)),
        0,
    )
    header = rows[index]
    headers = _headers(header.cells)
    width = len(headers)
    titles = tuple(" ".join(c for c in r.cells if c.strip()) for r in rows[:index])
    data = [
        Row(r.number, tuple((list(r.cells) + [""] * width)[:width]))
        for r in rows[index + 1 :]
        if any(c.strip() for c in r.cells[:width])
    ]
    return header.number, headers, titles, data


def inspect(
    data: bytes,
    filename: str,
    *,
    sheet: str | None = None,
    score_sheet: SheetScorer | None = None,
) -> Inspection:
    parsed = parse_file(data, filename, max_size=IMPORT_SIZE_CEILING, max_rows=MAX_IMPORT_ROWS)
    sheets = [s for s in parsed.sheets if s.headers]
    if not sheets:
        raise ImportFileError(_("The file is empty."), code="imports.file.empty")
    names = tuple(s.name for s in sheets)
    located = {s.name: locate_header(s) for s in sheets}
    if sheet is not None:
        if sheet not in names:
            raise ImportFileError(
                _("The workbook has no sheet named %(sheet)s.") % {"sheet": sheet},
                code="xero_import.file.sheet_unknown",
            )
        chosen = sheet
    elif score_sheet is not None and len(sheets) > 1:
        chosen = max(names, key=lambda n: (score_sheet(located[n][1]), len(located[n][3])))
    else:
        chosen = max(names, key=lambda n: (len(located[n][3]), -names.index(n)))
    header_row, headers, titles, rows = located[chosen]
    return Inspection(
        filename=filename,
        format=parsed.format,
        encoding=parsed.encoding,
        bom=has_bom(data),
        delimiter=parsed.delimiter,
        sheets=names,
        sheet=chosen,
        header_row=header_row,
        title_rows=titles,
        headers=headers,
        rows=tuple(rows),
    )
