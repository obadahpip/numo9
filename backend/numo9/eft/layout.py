"""The CPA Standard 005 record layout (N-06-T03) — one table shared by the builder, the validator
and the decoder page (docs/payments/cpa005.md §3).

Positions are 1-based and inclusive; kind ``n`` numeric (right-justified, zero-filled), ``a``
alphanumeric (left-justified, blank-filled).
"""

from __future__ import annotations

from decimal import Decimal

#: A logical record: 1464 characters; a detail record is a 24-character prefix + 6 segments of 240.
RECORD = 1464
PREFIX = 24
SEGMENT = 240
SEGMENTS = 6
#: The largest amount of one payment (10 digits of cents) and of a trailer total (14 digits).
MAX_AMOUNT = Decimal("99999999.99")
MAX_TOTAL_CENTS = 10**14 - 1
#: Record separators by originator setting (``EFTOriginator.record_separator``).
SEPARATORS: dict[str, bytes] = {"crlf": b"\r\n", "lf": b"\n", "none": b""}
CURRENCIES = frozenset({"CAD", "USD"})

Field = tuple[str, int, int, str]

#: Positions 1–24 of every record.
COMMON: tuple[Field, ...] = (
    ("record_type", 1, 1, "a"),
    ("record_count", 2, 10, "n"),
    ("originator_id", 11, 20, "a"),
    ("file_creation_number", 21, 24, "n"),
)

#: record type → its fields (C and D records: the common prefix, then segments).
FIELDS: dict[str, tuple[Field, ...]] = {
    "A": (
        *COMMON,
        ("creation_date", 25, 30, "n"),
        ("data_centre", 31, 35, "n"),
        ("communication_area", 36, 55, "a"),
        ("currency", 56, 58, "a"),
        ("filler", 59, 1464, "a"),
    ),
    "C": COMMON,
    "D": COMMON,
    "Z": (
        *COMMON,
        ("debit_value", 25, 38, "n"),
        ("debit_count", 39, 46, "n"),
        ("credit_value", 47, 60, "n"),
        ("credit_count", 61, 68, "n"),
        ("e_value", 69, 82, "n"),
        ("e_count", 83, 90, "n"),
        ("f_value", 91, 104, "n"),
        ("f_count", 105, 112, "n"),
        ("filler", 113, 1464, "a"),
    ),
}

#: The fields of one 240-character segment of a C or D record, 1-based within the segment.
SEGMENT_FIELDS: tuple[Field, ...] = (
    ("transaction_type", 1, 3, "n"),
    ("amount", 4, 13, "n"),
    ("due_date", 14, 19, "n"),
    ("institution_id", 20, 28, "n"),
    ("account", 29, 40, "a"),
    ("trace_number", 41, 62, "n"),
    ("stored_transaction_type", 63, 65, "n"),
    ("short_name", 66, 80, "a"),
    ("payee_name", 81, 110, "a"),
    ("long_name", 111, 140, "a"),
    ("user_id", 141, 150, "a"),
    ("cross_reference", 151, 169, "a"),
    ("return_institution_id", 170, 178, "n"),
    ("return_account", 179, 190, "a"),
    ("sundry", 191, 205, "a"),
    ("filler", 206, 227, "a"),
    ("settlement_code", 228, 229, "a"),
    ("invalid_data_element", 230, 240, "n"),
)


def segment_offset(index: int) -> int:
    """0-based offset of segment ``index`` (0–5) in a detail record: 24, 264, 504 …"""
    return PREFIX + index * SEGMENT


def width(fields: tuple[Field, ...]) -> int:
    return sum(end - start + 1 for _name, start, end, _kind in fields)


assert width(FIELDS["A"]) == RECORD  # noqa: S101 — the layout adds up
assert width(FIELDS["Z"]) == RECORD  # noqa: S101
assert width(SEGMENT_FIELDS) == SEGMENT  # noqa: S101
assert PREFIX + SEGMENTS * SEGMENT == RECORD  # noqa: S101
