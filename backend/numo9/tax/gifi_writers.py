"""GIFI export writers (G-07-T07): CSV and the GIFI flat file, plus the flat-file validator.

**CSV** (``render_csv(export, schedule141)``) — UTF-8 with a BOM (spreadsheets open it with the
accents right), comma-separated, one header row ``schedule,code,description,amount,total`` then
the Schedule 100 lines, the Schedule 125 lines (amounts in dollars and cents, a dot as the decimal
mark, a minus sign for negatives, ``total`` = 1 on computed lines) and the Schedule 141 answers
(``141,<key>,<question>,<answer>,``). It is for review and for T2 programs that import a
spreadsheet.

**GIFI flat file** (``render_gfi(export)``, ``.gfi``) — the format T2 preparation programs import
GIFI data from: plain ASCII, one record per line ``CODE,AMOUNT`` and CRLF line ends, no header;
``CODE`` the four-digit GIFI code, ``AMOUNT`` whole dollars (GIFI takes no cents: the export is
built with ``whole_dollars``, its rounding on 3740) with a leading ``-`` for negatives and no
separators; Schedule 100 records first, then Schedule 125, each in code order; item lines with a
zero amount are left out, the required totals (2599, 3499, 3620, 3640, 8299, 9368, 9999) are
always written.

``validate_gfi(content)`` — the format validator the tests use as the T2 import harness:
returns the problems found (record syntax, unknown or duplicate codes, schedule order, missing
required totals, 2599 ≠ 3640, totals that don't add up from the records).
"""

from __future__ import annotations

import csv
import io
import re
from decimal import Decimal

from django.utils.text import slugify

from numo9.ledger.models import GifiCode

from .gifi_export import GifiExport, GifiLine
from .schedule141 import Schedule141Block, rows

REQUIRED_TOTALS = ("2599", "3499", "3620", "3640", "8299", "9368", "9999")
RECORD = re.compile(r"^(?P<code>[0-9]{4}),(?P<amount>-?[0-9]+)$")
CSV_TYPE = "text/csv; charset=utf-8"
GFI_TYPE = "text/plain; charset=us-ascii"


def _money(value: Decimal) -> str:
    return f"{value:.2f}"


def _ordered(export: GifiExport) -> list[GifiLine]:
    return export.schedule(100) + export.schedule(125)


def render_csv(export: GifiExport, schedule141: Schedule141Block | None = None) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(["schedule", "code", "description", "amount", "total"])
    for line in _ordered(export):
        writer.writerow(
            [line.schedule, line.code, line.description, _money(line.amount), int(line.is_total)]
        )
    if schedule141 is not None:
        for _part, key, question, answer in rows(schedule141):
            writer.writerow(["141", key, question, answer, ""])
    return ("﻿" + buffer.getvalue()).encode("utf-8")


def render_gfi(export: GifiExport) -> bytes:
    if not export.whole_dollars:
        raise ValueError("The GIFI flat file takes whole dollars: build the export with them.")
    records = []
    for line in _ordered(export):
        if line.amount == 0 and line.code not in REQUIRED_TOTALS:
            continue
        records.append(f"{line.code},{int(line.amount)}")
    return ("\r\n".join(records) + "\r\n").encode("ascii")


def filename(export: GifiExport, extension: str) -> str:
    name = slugify(export.organisation.name) or "organisation"
    return f"gifi-{name}-{export.end:%Y%m%d}.{extension}"


# ---- validator (the T2 import harness) --------------------------------------------------------


def validate_gfi(content: bytes) -> list[str]:
    """Problems of a GIFI flat file (module docstring); an empty list = it imports."""
    problems: list[str] = []
    try:
        text = content.decode("ascii")
    except UnicodeDecodeError:
        return ["not ASCII"]
    if not text.endswith("\r\n"):
        problems.append("the last record has no CRLF")
    lines = text.split("\r\n")[:-1] if text.endswith("\r\n") else text.split("\r\n")
    codes = {row.code: row for row in GifiCode.objects.all()}
    amounts: dict[str, int] = {}
    last_schedule, last_code = 0, ""
    for number, record in enumerate(lines, start=1):
        match = RECORD.match(record)
        if match is None:
            problems.append(f"line {number}: {record!r} is not CODE,AMOUNT")
            continue
        code, amount = match["code"], int(match["amount"])
        gifi = codes.get(code)
        if gifi is None:
            problems.append(f"line {number}: {code} is not a GIFI code")
            continue
        if code in amounts:
            problems.append(f"line {number}: {code} appears twice")
        if (gifi.schedule, code) < (last_schedule, last_code):
            problems.append(f"line {number}: {code} is out of order")
        last_schedule, last_code = gifi.schedule, code
        amounts[code] = amount
    for code in REQUIRED_TOTALS:
        if code not in amounts:
            problems.append(f"required total {code} is missing")
    if problems:
        return problems
    return _check_sums(amounts, codes)


def _check_sums(amounts: dict[str, int], codes: dict[str, GifiCode]) -> list[str]:
    """The totals a T2 program recomputes from the item records."""
    problems: list[str] = []

    def raw(code: str) -> int:
        return amounts[code] * codes[code].sign

    items = {code: raw(code) for code in amounts if not codes[code].is_summary}

    def between(first: int, last: int) -> int:
        return sum(value for code, value in items.items() if first <= int(code) <= last)

    expected = {
        "2599": between(1000, 2599),
        "3499": between(2600, 3499),
        "8299": between(8000, 8298),
        "9368": between(8300, 9366),
        "9999": between(7000, 9997) - between(7000, 7020),
    }
    for code, value in expected.items():
        if raw(code) != value:
            problems.append(
                f"{code} is {amounts[code]} but the records add up to {value * codes[code].sign}"
            )
    if amounts["2599"] != amounts["3640"]:
        problems.append(f"2599 ({amounts['2599']}) is not 3640 ({amounts['3640']})")
    if amounts["3640"] != amounts["3499"] + amounts["3620"]:
        problems.append("3640 is not 3499 + 3620")
    return problems
