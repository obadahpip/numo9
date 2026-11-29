"""CPA 005 layout validator (E-06-T05): checks an EFT file against the Standard 005 layout the
writer follows (``cpa005.FIELDS``) — an internal tool for support and for testing bank-specific
variants; ``manage.py validate_cpa005 <file>…`` runs it.

``validate(content)`` → the problems found (empty when the file is valid), each naming the record
(1-based), the field and what is wrong:

- **records** — every logical record is exactly 1464 characters (records split on CR LF or LF; a
  stream without line ends is cut every 1464); ASCII only;
- **order** — one A header first, one Z trailer last, C (credit) or D (debit) records between,
  at least one;
- **record count** — positions 2–10 count the records from 000000001 without gaps;
- **same file** — every record carries the header's originator ID and file creation number;
- **fields** — numeric fields hold digits; dates are ``0YYDDD`` with a real day of the year; the
  currency is CAD or USD; in each used segment the amount is more than zero, the institution ID
  is ``0`` + 8 digits, the account and payee name aren't blank; a blank segment is followed only
  by blank segments;
- **totals** — the trailer's value and number of credits (and debits) equal the sums of the C
  (and D) segments; error corrections (E / F) are zero.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .cpa005 import FIELDS, RECORD, SEGMENT, SEGMENT_FIELDS, SEGMENTS

CURRENCIES = frozenset({"CAD", "USD"})


@dataclass(frozen=True)
class Problem:
    record: int
    field: str
    message: str

    def __str__(self) -> str:
        return f"record {self.record}: {self.field}: {self.message}"


def split_records(content: bytes) -> list[bytes]:
    if b"\n" in content:
        rows = content.replace(b"\r\n", b"\n").split(b"\n")
        return rows[:-1] if rows and rows[-1] == b"" else rows
    return [content[i : i + RECORD] for i in range(0, len(content), RECORD)] or [b""]


def _julian_ok(text: str) -> bool:
    if len(text) != 6 or not text.isdigit() or text[0] != "0":
        return False
    year, day = 2000 + int(text[1:3]), int(text[3:6])
    last = 366 if (dt.date(year, 12, 31).timetuple().tm_yday == 366) else 365
    return 1 <= day <= last


def _fields(
    record: str, layout: tuple[tuple[str, int, int, str], ...], offset: int = 0
) -> dict[str, str]:
    return {name: record[offset + start - 1 : offset + end] for name, start, end, _k in layout}


def _numeric(
    found: list[Problem],
    n: int,
    values: dict[str, str],
    layout: tuple[tuple[str, int, int, str], ...],
    prefix: str = "",
) -> None:
    for name, _start, _end, kind in layout:
        if kind == "n" and not values[name].isdigit():
            found.append(Problem(n, prefix + name, "isn't numeric (zero-filled digits)"))


def _segments(found: list[Problem], n: int, record: str) -> tuple[int, int]:
    """Check a C/D record's segments; returns (value in cents, count) of the used ones."""
    value = count = 0
    blank_seen = False
    for index in range(SEGMENTS):
        offset = 24 + index * SEGMENT
        text = record[offset : offset + SEGMENT]
        prefix = f"segment {index + 1} "
        if not text.strip():
            blank_seen = True
            continue
        if blank_seen:
            found.append(Problem(n, prefix.strip(), "follows a blank segment"))
        values = _fields(record, SEGMENT_FIELDS, offset)
        _numeric(found, n, values, SEGMENT_FIELDS, prefix)
        if values["amount"].isdigit():
            if int(values["amount"]) <= 0:
                found.append(Problem(n, prefix + "amount", "is zero"))
            value += int(values["amount"])
        if not _julian_ok(values["due_date"]):
            found.append(Problem(n, prefix + "due_date", "isn't a 0YYDDD date"))
        if not values["institution_id"].startswith("0"):
            found.append(Problem(n, prefix + "institution_id", "isn't 0 + institution + transit"))
        if not values["account"].strip():
            found.append(Problem(n, prefix + "account", "is blank"))
        if not values["payee_name"].strip():
            found.append(Problem(n, prefix + "payee_name", "is blank"))
        count += 1
    if count == 0:
        found.append(Problem(n, "segments", "the record has no payment"))
    return value, count


def validate(content: bytes) -> list[Problem]:
    """The problems of a CPA 005 file (module docstring)."""
    found: list[Problem] = []
    rows = split_records(content)
    records: list[str] = []
    for n, raw in enumerate(rows, start=1):
        try:
            text = raw.decode("ascii")
        except UnicodeDecodeError:
            found.append(Problem(n, "record", "has characters that aren't ASCII"))
            text = raw.decode("ascii", "replace")
        if len(text) != RECORD:
            found.append(Problem(n, "record", f"is {len(text)} characters, not {RECORD}"))
        records.append(text.ljust(RECORD)[:RECORD])
    if len(records) < 3:
        found.append(
            Problem(1, "file", "needs a header A, at least one C or D record and a trailer Z")
        )
    kinds = [r[:1] for r in records]
    if not kinds or kinds[0] != "A":
        found.append(Problem(1, "record_type", "the first record isn't the header A"))
    if not kinds or kinds[-1] != "Z":
        found.append(Problem(len(records), "record_type", "the last record isn't the trailer Z"))
    header = records[0] if records else " " * RECORD
    totals = {"C": [0, 0], "D": [0, 0]}
    for n, record in enumerate(records, start=1):
        kind = record[:1]
        if (
            kind not in ("A", "C", "D", "Z")
            or (kind == "A" and n != 1)
            or (kind == "Z" and n != len(records))
        ):
            found.append(Problem(n, "record_type", f"{kind!r} is out of place"))
            continue
        layout = FIELDS["C" if kind == "D" else kind]
        values = _fields(record, layout)
        _numeric(found, n, values, layout)
        if values["record_count"] != f"{n:09d}":
            found.append(
                Problem(n, "record_count", f"is {values['record_count']}, expected {n:09d}")
            )
        if n > 1:
            for name in ("originator_id", "file_creation_number"):
                if values[name] != _fields(header, FIELDS["A"])[name]:
                    found.append(Problem(n, name, "differs from the header's"))
        if kind == "A":
            if not values["originator_id"].strip():
                found.append(Problem(n, "originator_id", "is blank"))
            if not _julian_ok(values["creation_date"]):
                found.append(Problem(n, "creation_date", "isn't a 0YYDDD date"))
            if values["currency"] not in CURRENCIES:
                found.append(Problem(n, "currency", f"{values['currency']!r} isn't CAD or USD"))
        elif kind in ("C", "D"):
            value, count = _segments(found, n, record)
            totals[kind][0] += value
            totals[kind][1] += count
        else:
            expected = {
                "credit_value": totals["C"][0],
                "credit_count": totals["C"][1],
                "debit_value": totals["D"][0],
                "debit_count": totals["D"][1],
                "e_value": 0,
                "e_count": 0,
                "f_value": 0,
                "f_count": 0,
            }
            for name, want in expected.items():
                if values[name].isdigit() and int(values[name]) != want:
                    found.append(
                        Problem(n, name, f"is {int(values[name])}, the records add up to {want}")
                    )
    return found
