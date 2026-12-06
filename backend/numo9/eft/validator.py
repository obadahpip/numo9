"""CPA 005 validator and decoder (N-06-T07) — docs/payments/cpa005.md §8.

``validate(content)`` → the ``Problem``s of a file (empty when valid), each naming the record
(1-based), the field and what is wrong:

- **records** — every logical record is exactly 1464 characters, ASCII only (records split on
  CR LF or LF; a stream without separators is cut every 1464);
- **order** — one A header first, one Z trailer last, C (credit) or D (debit) records between,
  at least one;
- **record count** — positions 2–10 count the records from 000000001 without gaps;
- **same file** — every record carries the header's originator ID and file creation number;
- **fields** — numeric fields hold digits; dates are ``0YYDDD`` with a real day of the year; the
  currency is CAD or USD; in every used segment the amount is more than zero, the institution ID
  is ``0`` + 8 digits, the account and payee name aren't blank; an unused segment (blank, or
  zero-filled numeric fields) is followed only by unused segments;
- **totals** — the trailer's value and number of credits and debits equal the sums of the C and
  D segments; error corrections (E / F) are zero.

``decode(content)`` → ``Decoded``: every record split into its named fields (and segments), the
totals the records add up to, the trailer's totals and the problems — the developer decoder page
(N-06-T10) shows it. The builder re-parses every file it writes with ``validate`` before it is
stored (N-06-T08); ``manage.py validate_cpa005`` runs it from the command line.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from .layout import CURRENCIES, FIELDS, PREFIX, RECORD, SEGMENT, SEGMENT_FIELDS, SEGMENTS, Field


@dataclass(frozen=True)
class Problem:
    record: int
    field: str
    message: str

    def __str__(self) -> str:
        return f"record {self.record}: {self.field}: {self.message}"

    def as_dict(self) -> dict[str, Any]:
        return {"record": self.record, "field": self.field, "message": self.message}


@dataclass
class Decoded:
    records: list[dict[str, Any]] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)
    totals: dict[str, int] = field(default_factory=dict)  # what the records add up to (cents)

    @property
    def valid(self) -> bool:
        return not self.problems

    def as_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "records": self.records,
            "problems": [p.as_dict() for p in self.problems],
            "totals": self.totals,
        }


def split_records(content: bytes) -> list[bytes]:
    if b"\n" in content:
        rows = content.replace(b"\r\n", b"\n").split(b"\n")
        return rows[:-1] if rows and rows[-1] == b"" else rows
    return [content[i : i + RECORD] for i in range(0, len(content), RECORD)] or [b""]


def julian_ok(text: str) -> bool:
    if len(text) != 6 or not text.isdigit() or text[0] != "0":
        return False
    year, day = 2000 + int(text[1:3]), int(text[3:6])
    return 1 <= day <= dt.date(year, 12, 31).timetuple().tm_yday


def julian_date(text: str) -> str | None:
    if not julian_ok(text):
        return None
    return (
        dt.date(2000 + int(text[1:3]), 1, 1) + dt.timedelta(days=int(text[3:6]) - 1)
    ).isoformat()


def fields_of(record: str, layout: tuple[Field, ...], offset: int = 0) -> dict[str, str]:
    return {name: record[offset + start - 1 : offset + end] for name, start, end, _k in layout}


def _shown(layout: tuple[Field, ...], values: dict[str, str], offset: int = 0) -> list[Any]:
    return [
        {
            "name": name,
            "start": offset + start,
            "end": offset + end,
            "kind": kind,
            "value": values[name],
        }
        for name, start, end, kind in layout
        if name != "filler"
    ]


def unused(segment: str) -> bool:
    """A segment that holds no payment: blank, or zero-filled numeric fields and blanks."""
    if not segment.strip():
        return True
    values = fields_of(segment, SEGMENT_FIELDS)
    return all(
        (set(value) <= {"0"} if kind == "n" else not value.strip())
        for (name, _s, _e, kind), value in zip(SEGMENT_FIELDS, values.values(), strict=True)
    )


def _numeric(
    found: list[Problem], n: int, values: dict[str, str], layout: tuple[Field, ...], prefix: str
) -> None:
    for name, _start, _end, kind in layout:
        if kind == "n" and not values[name].isdigit():
            found.append(Problem(n, prefix + name, "isn't numeric (zero-filled digits)"))


def _segments(found: list[Problem], n: int, record: str) -> tuple[int, int, list[Any]]:
    """Check a C/D record's segments: (value in cents, count, decoded segments) of used ones."""
    value = count = 0
    shown: list[Any] = []
    unused_seen = False
    for index in range(SEGMENTS):
        offset = PREFIX + index * SEGMENT
        text = record[offset : offset + SEGMENT]
        prefix = f"segment {index + 1} "
        if unused(text):
            unused_seen = True
            continue
        if unused_seen:
            found.append(Problem(n, prefix.strip(), "follows an unused segment"))
        values = fields_of(record, SEGMENT_FIELDS, offset)
        _numeric(found, n, values, SEGMENT_FIELDS, prefix)
        if values["amount"].isdigit():
            if int(values["amount"]) <= 0:
                found.append(Problem(n, prefix + "amount", "is zero"))
            value += int(values["amount"])
        if not julian_ok(values["due_date"]):
            found.append(Problem(n, prefix + "due_date", "isn't a 0YYDDD date"))
        if not values["institution_id"].startswith("0"):
            found.append(Problem(n, prefix + "institution_id", "isn't 0 + institution + transit"))
        if not values["account"].strip():
            found.append(Problem(n, prefix + "account", "is blank"))
        if not values["payee_name"].strip():
            found.append(Problem(n, prefix + "payee_name", "is blank"))
        count += 1
        shown.append(
            {
                "segment": index + 1,
                "fields": _shown(SEGMENT_FIELDS, values, offset),
                "amount_cents": int(values["amount"]) if values["amount"].isdigit() else None,
                "due_date": julian_date(values["due_date"]),
            }
        )
    if count == 0:
        found.append(Problem(n, "segments", "the record has no payment"))
    return value, count, shown


def decode(content: bytes) -> Decoded:
    """Every record's fields, the totals and the problems (module docstring)."""
    result = Decoded()
    found = result.problems
    texts: list[str] = []
    for n, raw in enumerate(split_records(content), start=1):
        try:
            text = raw.decode("ascii")
        except UnicodeDecodeError:
            found.append(Problem(n, "record", "has characters that aren't ASCII"))
            text = raw.decode("ascii", "replace")
        if len(text) != RECORD:
            found.append(Problem(n, "record", f"is {len(text)} characters, not {RECORD}"))
        texts.append(text.ljust(RECORD)[:RECORD])
    if len(texts) < 3:
        found.append(
            Problem(1, "file", "needs a header A, at least one C or D record and a trailer Z")
        )
    kinds = [t[:1] for t in texts]
    if not kinds or kinds[0] != "A":
        found.append(Problem(1, "record_type", "the first record isn't the header A"))
    if not kinds or kinds[-1] != "Z":
        found.append(Problem(len(texts), "record_type", "the last record isn't the trailer Z"))
    header = fields_of(texts[0] if texts else " " * RECORD, FIELDS["A"])
    totals = {"C": [0, 0], "D": [0, 0]}
    for n, record in enumerate(texts, start=1):
        kind = record[:1]
        if (
            kind not in FIELDS
            or (kind == "A" and n != 1)
            or (kind == "Z" and n != len(texts))
            or (kind in ("C", "D") and n in (1, len(texts)))
        ):
            found.append(Problem(n, "record_type", f"{kind!r} is out of place"))
            result.records.append({"record": n, "type": kind, "fields": [], "segments": []})
            continue
        layout = FIELDS[kind]
        values = fields_of(record, layout)
        _numeric(found, n, values, layout, "")
        entry: dict[str, Any] = {
            "record": n,
            "type": kind,
            "fields": _shown(layout, values),
            "segments": [],
        }
        if values["record_count"] != f"{n:09d}":
            found.append(
                Problem(n, "record_count", f"is {values['record_count']}, expected {n:09d}")
            )
        if n > 1:
            for name in ("originator_id", "file_creation_number"):
                if values[name] != header[name]:
                    found.append(Problem(n, name, "differs from the header's"))
        if kind == "A":
            if not values["originator_id"].strip():
                found.append(Problem(n, "originator_id", "is blank"))
            if not julian_ok(values["creation_date"]):
                found.append(Problem(n, "creation_date", "isn't a 0YYDDD date"))
            entry["creation_date"] = julian_date(values["creation_date"])
            if values["currency"] not in CURRENCIES:
                found.append(Problem(n, "currency", f"{values['currency']!r} isn't CAD or USD"))
        elif kind in ("C", "D"):
            value, count, shown = _segments(found, n, record)
            totals[kind][0] += value
            totals[kind][1] += count
            entry["segments"] = shown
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
        result.records.append(entry)
    result.totals = {
        "credit_value": totals["C"][0],
        "credit_count": totals["C"][1],
        "debit_value": totals["D"][0],
        "debit_count": totals["D"][1],
        "records": len(texts),
    }
    return result


def validate(content: bytes) -> list[Problem]:
    """The problems of a CPA 005 file (module docstring)."""
    return decode(content).problems
