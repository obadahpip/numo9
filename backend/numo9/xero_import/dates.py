"""Date-format detection and parsing (T-01-T11).

Xero writes dates the way the organisation's region says: ``03-06-2026`` / ``03/06/2026``
(English Canada — day first), ``06/03/2026`` (a US-region file — month first), ``2026-06-03``
(an XLSX cell, read as ISO by the parser) and ``3 Jun 2026`` / ``26 October 2026`` in reports.
A file's format is decided once, from its date columns:

- a value with a part above 12 is **unambiguous** (``15-06-2026`` can only be day first); the
  first such row decides between day first and month first, and is reported (``row``) so the
  person sees why;
- values that fit only one format (ISO, a month name) decide on their own;
- when every value is ambiguous (all days ≤ 12) the file is read **day first** — Xero Canada's
  export default — and the decision is flagged ``ambiguous`` for the person to confirm;
- values that fit no format are counted (``unreadable``) and their rows rejected later by the
  row schemas (T-01-T13).

The decision is stored on ``ImportFile.date_format`` (``dmy``, ``mdy``, ``ymd``, ``text``) and
the person can change it (``PATCH`` of the file).
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Iterable
from dataclasses import dataclass

DMY = "dmy"
MDY = "mdy"
YMD = "ymd"
TEXT = "text"
FORMATS = (DMY, MDY, YMD, TEXT)

_NUMERIC = re.compile(r"^\s*(\d{1,4})[-/.](\d{1,2})[-/.](\d{1,4})(?:[T ][\d:.]+)?\s*$")
_TEXT = re.compile(r"^\s*(\d{1,2})\s+([A-Za-zéèûôÉ.]+)\s+(\d{2,4})\s*$")
_TEXT_US = re.compile(r"^\s*([A-Za-zéèûôÉ.]+)\s+(\d{1,2}),?\s+(\d{4})\s*$")

MONTHS: dict[str, int] = {}
for _number, _names in enumerate(
    (
        ("jan", "january", "janv", "janvier"),
        ("feb", "february", "fev", "fevr", "février", "févr", "fevrier"),
        ("mar", "march", "mars"),
        ("apr", "april", "avr", "avril"),
        ("may", "mai"),
        ("jun", "june", "juin"),
        ("jul", "july", "juil", "juillet"),
        ("aug", "august", "aout", "août"),
        ("sep", "sept", "september", "septembre"),
        ("oct", "october", "octobre"),
        ("nov", "november", "novembre"),
        ("dec", "december", "déc", "décembre", "decembre"),
    ),
    start=1,
):
    for _name in _names:
        MONTHS[_name] = _number


def _year(text: str) -> int:
    year = int(text)
    return year + 2000 if year < 100 else year


def _make(year: int, month: int, day: int) -> dt.date | None:
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


def parse_date(text: str, fmt: str) -> dt.date | None:
    """``text`` read with ``fmt`` (ISO and month-name dates are read whatever ``fmt`` says)."""
    value = (text or "").strip()
    if not value:
        return None
    numeric = _NUMERIC.match(value)
    if numeric:
        a, b, c = numeric.groups()
        if len(a) == 4:  # ISO / year first
            return _make(int(a), int(b), int(c))
        if fmt == MDY:
            return _make(_year(c), int(a), int(b))
        return _make(_year(c), int(b), int(a))  # day first (also the ambiguous default)
    written = _TEXT.match(value)
    if written:
        day, month, year = written.groups()
        number = MONTHS.get(month.rstrip(".").casefold())
        return _make(_year(year), number, int(day)) if number else None
    us = _TEXT_US.match(value)
    if us:
        month, day, year = us.groups()
        number = MONTHS.get(month.rstrip(".").casefold())
        return _make(int(year), number, int(day)) if number else None
    return None


def kind_of(text: str) -> tuple[str, str | None]:
    """(``dmy`` / ``mdy`` / ``ambiguous`` / ``ymd`` / ``text`` / ``invalid``, decided format)."""
    value = (text or "").strip()
    numeric = _NUMERIC.match(value)
    if numeric:
        a, b, c = numeric.groups()
        if len(a) == 4:
            return ("ymd", YMD) if _make(int(a), int(b), int(c)) else ("invalid", None)
        first, second, year = int(a), int(b), _year(c)
        day_first = _make(year, second, first) is not None
        month_first = _make(year, first, second) is not None
        if day_first and not month_first:
            return DMY, DMY
        if month_first and not day_first:
            return MDY, MDY
        if day_first and month_first:
            return "ambiguous", None
        return "invalid", None
    if parse_date(value, DMY) is not None:
        return TEXT, TEXT
    return "invalid", None


@dataclass(frozen=True)
class DateDecision:
    format: str
    row: int | None  # the row that decided (None: nothing decided, default used)
    value: str  # that row's value
    ambiguous: bool
    checked: int
    unreadable: int

    def as_dict(self) -> dict[str, object]:
        return {
            "format": self.format,
            "row": self.row,
            "value": self.value,
            "ambiguous": self.ambiguous,
            "checked": self.checked,
            "unreadable": self.unreadable,
        }


def detect_format(values: Iterable[tuple[int, str]]) -> DateDecision:
    """Decide from ``(row number, value)`` pairs of the date columns (module docstring)."""
    checked = unreadable = 0
    numeric_seen = False
    fallback: tuple[str, int, str] | None = None
    for row, value in values:
        if not (value or "").strip():
            continue
        checked += 1
        kind, decided = kind_of(value)
        if kind == "invalid":
            unreadable += 1
            continue
        if kind in (DMY, MDY):
            return DateDecision(kind, row, value, False, checked, unreadable)
        if kind == "ambiguous":
            numeric_seen = True
        elif decided and fallback is None:
            fallback = (decided, row, value)
    if numeric_seen:
        return DateDecision(DMY, None, "", True, checked, unreadable)
    if fallback is not None:
        fmt, row, value = fallback
        return DateDecision(fmt, row, value, False, checked, unreadable)
    return DateDecision(DMY, None, "", checked > 0, checked, unreadable)


_AS_AT = re.compile(r"\bas (?:at|of)\s+(.+)$", re.IGNORECASE)
_PERIOD = re.compile(r"\bto\s+(\d{1,2}\s+[A-Za-zéû.]+\s+\d{4})\s*$", re.IGNORECASE)


def report_date(titles: Iterable[str]) -> dt.date | None:
    """The date a report export is "as at" (T-01-T33): "As at 30 June 2026" (trial balance, aged
    receivables / payables) or the end of "For the period 1 January 2026 to 26 October 2026"
    (account transactions); ``None`` for a plain export."""
    for title in titles:
        text = title.strip()
        found = _AS_AT.search(text) or _PERIOD.search(text)
        if found:
            day = parse_date(found.group(1).strip(), TEXT)
            if day is not None:
                return day
    return None
