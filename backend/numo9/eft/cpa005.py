"""CPA Standard 005 record builders (N-06-T03) — pure functions, no database.

docs/payments/cpa005.md describes the layout; ``numo9.eft.layout`` holds the positions.

- ``julian(day)`` → ``0YYDDD``; ``cents(amount)`` → whole cents (more than zero, at most
  99,999,999.99, else ``eft.amount.range``); ``numeric(value, width)`` right-justified,
  zero-filled (``eft.field.numeric`` / ``eft.field.too_long``); ``alpha(value, width)``
  left-justified, blank-filled, transliterated to the bank character set (``numo9.eft.charset``,
  N-06-T05);
- ``header_record`` (A), ``segment`` (one payment, 240), ``blank_segment``, ``detail_record``
  (C / D: prefix + 6 segments), ``trailer_record`` (Z: totals and counts of credits and debits);
- ``chunks(payments)`` — segmentation: six payments per detail record, credits then debits
  (N-06-T04); ``records(...)`` numbers A, the detail records and Z from 000000001;
- ``build_file(settings, file_creation_number, creation_date, payments)`` → bytes: A, the detail
  records, Z, each followed by the originator's record separator.

``settings`` is anything with the originator's values (``numo9.eft.originators.PlainOriginator``,
or a ``Settings`` built by hand): originator ID, data centre, short / long name, return
institution / transit / account, transaction code, currency, record separator, unused segment
fill, upper case. A ``Payment`` may carry its own transaction code (otherwise the originator's).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Protocol

from .charset import Problem, check, transliterate
from .layout import MAX_AMOUNT, PREFIX, RECORD, SEGMENT, SEGMENT_FIELDS, SEGMENTS, SEPARATORS


class BuildError(ValueError):
    """A value the CPA 005 layout can't hold: ``code`` (``eft.…``), ``field`` and ``params``."""

    def __init__(self, code: str, message: str, *, field: str = "", **params: Any) -> None:
        self.code = code
        self.field = field
        self.params = params
        super().__init__(message % params if params else message)


class InvalidInput(BuildError):
    """Values the file can't carry, found before building (``problems``, N-06-T05)."""

    def __init__(self, problems: list[Problem]) -> None:
        self.problems = problems
        first = problems[0]
        super().__init__(first.code, "%(text)s", field=first.field, text=first.text())


class OriginatorSettings(Protocol):
    """The originator values the builder reads (read-only)."""

    @property
    def originator_id(self) -> str: ...

    @property
    def data_centre(self) -> str: ...

    @property
    def short_name(self) -> str: ...

    @property
    def long_name(self) -> str: ...

    @property
    def return_institution(self) -> str: ...

    @property
    def return_transit(self) -> str: ...

    @property
    def return_account(self) -> str: ...

    @property
    def transaction_code(self) -> str: ...

    @property
    def currency(self) -> str: ...

    @property
    def record_separator(self) -> str: ...

    @property
    def unused_segment_fill(self) -> str: ...

    @property
    def uppercase(self) -> bool: ...


@dataclass(frozen=True)
class Settings:
    """Originator values given by hand (tests, the E-06 adapter)."""

    originator_id: str
    data_centre: str
    short_name: str
    long_name: str
    return_institution: str
    return_transit: str
    return_account: str
    transaction_code: str = "200"
    currency: str = "CAD"
    record_separator: str = "crlf"
    unused_segment_fill: str = "blank"
    uppercase: bool = False


@dataclass(frozen=True)
class Payment:
    """One payment (one segment): a credit ``C`` (deposit) or a debit ``D``."""

    amount: Decimal
    due_date: dt.date
    institution: str
    transit: str
    account: str
    payee_name: str
    cross_reference: str = ""
    sundry: str = ""
    transaction_code: str = ""
    kind: str = "C"


# ---- fields --------------------------------------------------------------------------------


def alpha(value: Any, width: int, *, upper: bool = False) -> str:
    """Left-justified, blank-filled, in the bank character set (``charset.transliterate``)."""
    return transliterate(value, upper=upper)[:width].ljust(width)


def numeric(value: int | str, width: int, field: str = "") -> str:
    text = str(value)
    name = field or "value"
    if not text.isdigit():
        raise BuildError(
            "eft.field.numeric",
            "%(name)s isn't digits: %(value)r",
            field=field,
            name=name,
            value=text,
        )
    if len(text) > width:
        raise BuildError(
            "eft.field.too_long",
            "%(name)s has %(length)s digits, the field holds %(width)s",
            field=field,
            name=name,
            length=len(text),
            width=width,
        )
    return text.rjust(width, "0")


def julian(day: dt.date) -> str:
    """``0YYDDD``: 0, the year's last two digits, the day of the year (2026-12-11 → 026345)."""
    return f"0{day.year % 100:02d}{day.timetuple().tm_yday:03d}"


def cents(amount: Decimal | int | str) -> int:
    """Whole cents of a payment (half up): more than 0.00 and at most 99,999,999.99 (10 digits)."""
    value = Decimal(amount).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if value <= 0 or value > MAX_AMOUNT:
        raise BuildError(
            "eft.amount.range",
            "the amount %(amount)s isn't between 0.01 and 99,999,999.99",
            field="amount",
            amount=f"{value:.2f}",
        )
    return int(value * 100)


def institution_id(institution: str, transit: str, field: str = "institution_id") -> str:
    """``0`` + institution (3) + transit (5): 9 digits."""
    return "0" + numeric(institution, 3, field) + numeric(transit, 5, field)


# ---- records -------------------------------------------------------------------------------


def prefix(kind: str, count: int, originator_id: str, file_creation_number: int) -> str:
    return (
        kind
        + numeric(count, 9, "record_count")
        + alpha(originator_id, 10)
        + numeric(file_creation_number, 4, "file_creation_number")
    )


def header_record(
    settings: OriginatorSettings, file_creation_number: int, creation_date: dt.date
) -> str:
    """The A record (count 1)."""
    record = (
        prefix("A", 1, settings.originator_id, file_creation_number)
        + julian(creation_date)
        + numeric(settings.data_centre, 5, "data_centre")
        + " " * 20
        + alpha(settings.currency, 3)
    )
    return record.ljust(RECORD)


def segment(settings: OriginatorSettings, payment: Payment) -> str:
    """One payment's 240 characters (docs/payments/cpa005.md §3.3)."""
    upper = settings.uppercase
    text = (
        numeric(payment.transaction_code or settings.transaction_code, 3, "transaction_code")
        + numeric(cents(payment.amount), 10, "amount")
        + julian(payment.due_date)
        + institution_id(payment.institution, payment.transit)
        + alpha(payment.account, 12)
        + "0" * 22
        + "000"
        + alpha(settings.short_name, 15, upper=upper)
        + alpha(payment.payee_name, 30, upper=upper)
        + alpha(settings.long_name, 30, upper=upper)
        + alpha(settings.originator_id, 10)
        + alpha(payment.cross_reference, 19, upper=upper)
        + institution_id(
            settings.return_institution, settings.return_transit, "return_institution_id"
        )
        + alpha(settings.return_account, 12)
        + alpha(payment.sundry, 15, upper=upper)
        + " " * 22
        + "  "
        + "0" * 11
    )
    assert len(text) == SEGMENT  # noqa: S101 — the layout adds up
    return text


def blank_segment(fill: str = "blank") -> str:
    """An unused segment: blank, or (``zeros``) numeric fields zero-filled and the rest blank."""
    if fill != "zeros":
        return " " * SEGMENT
    return "".join(
        ("0" if kind == "n" else " ") * (end - start + 1)
        for _name, start, end, kind in SEGMENT_FIELDS
    )


def detail_record(
    settings: OriginatorSettings,
    count: int,
    file_creation_number: int,
    payments: Sequence[Payment],
) -> str:
    """A C (or D) record: the prefix and up to six payments; unused segments filled."""
    if not 1 <= len(payments) <= SEGMENTS:
        raise BuildError(
            "eft.record.segments",
            "a detail record holds 1 to 6 payments, not %(n)s",
            n=len(payments),
        )
    kinds = {p.kind for p in payments}
    if len(kinds) != 1 or not kinds <= {"C", "D"}:
        raise BuildError("eft.record.kind", "a detail record holds only credits or only debits")
    body = "".join(segment(settings, p) for p in payments)
    body += blank_segment(settings.unused_segment_fill) * (SEGMENTS - len(payments))
    record = prefix(kinds.pop(), count, settings.originator_id, file_creation_number) + body
    assert len(record) == RECORD == PREFIX + SEGMENTS * SEGMENT  # noqa: S101
    return record


def trailer_record(
    settings: OriginatorSettings,
    count: int,
    file_creation_number: int,
    payments: Sequence[Payment],
) -> str:
    """The Z record: total value (cents, 14) and number (8) of debits, credits, E and F."""
    debits = [cents(p.amount) for p in payments if p.kind == "D"]
    credits = [cents(p.amount) for p in payments if p.kind == "C"]
    record = (
        prefix("Z", count, settings.originator_id, file_creation_number)
        + numeric(sum(debits), 14, "debit_value")
        + numeric(len(debits), 8, "debit_count")
        + numeric(sum(credits), 14, "credit_value")
        + numeric(len(credits), 8, "credit_count")
        + "0" * 14
        + "0" * 8
        + "0" * 14
        + "0" * 8
    )
    return record.ljust(RECORD)


def chunks(payments: Sequence[Payment]) -> list[list[Payment]]:
    """Segmentation (N-06-T04): the payments in detail records of up to 6 segments, in order —
    credits first, then debits (a record holds one kind). 13 credits → 6 + 6 + 1."""
    out: list[list[Payment]] = []
    for kind in ("C", "D"):
        same = [p for p in payments if p.kind == kind]
        out.extend(same[start : start + SEGMENTS] for start in range(0, len(same), SEGMENTS))
    unknown = [p.kind for p in payments if p.kind not in ("C", "D")]
    if unknown:
        raise BuildError("eft.record.kind", "unknown payment kind %(kind)r", kind=unknown[0])
    return out


def records(
    settings: OriginatorSettings,
    file_creation_number: int,
    creation_date: dt.date,
    payments: Sequence[Payment],
) -> list[str]:
    """The file's logical records: A, the detail records (six payments each), Z — numbered from
    000000001; the trailer's count is the number of records in the file."""
    if not payments:
        raise BuildError("eft.file.empty", "a file has at least one payment")
    out = [header_record(settings, file_creation_number, creation_date)]
    for chunk in chunks(payments):
        out.append(detail_record(settings, len(out) + 1, file_creation_number, chunk))
    out.append(trailer_record(settings, len(out) + 1, file_creation_number, payments))
    return out


def separator(settings: OriginatorSettings) -> bytes:
    try:
        return SEPARATORS[settings.record_separator]
    except KeyError:
        raise BuildError(
            "eft.file.separator",
            "unknown record separator %(value)r",
            value=settings.record_separator,
        ) from None


def build_file(
    settings: OriginatorSettings,
    file_creation_number: int,
    creation_date: dt.date,
    payments: Sequence[Payment],
    *,
    check_due_date: bool = True,
) -> bytes:
    """The CPA 005 file (module docstring). Every value is checked first (``charset.check``):
    ``InvalidInput`` lists every problem, so nothing half-valid is ever written. Without
    ``check_due_date`` a due date before the creation date is left to the bank (E-06)."""
    problems = check(settings, payments, creation_date if check_due_date else None)
    if problems:
        raise InvalidInput(problems)
    end = separator(settings)
    rows = records(settings, file_creation_number, creation_date, payments)
    return b"".join(row.encode("ascii") + end for row in rows)
