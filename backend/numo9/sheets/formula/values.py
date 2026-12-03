"""Values, coercion and number rules (spec §3, §4)."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Context
from typing import Any, Union

DIV0, VALUE, REF, NAME, NA, NUM, CIRC, ERROR = (
    "#DIV/0!",
    "#VALUE!",
    "#REF!",
    "#NAME?",
    "#N/A",
    "#NUM!",
    "#CIRC",
    "#ERROR!",
)
#: Error literals a formula may contain (spec §2).
ERROR_LITERALS = (DIV0, VALUE, REF, NAME, NA, NUM)


@dataclass(frozen=True)
class ErrorValue:
    code: str
    path: tuple[str, ...] | None = field(default=None, compare=False)


class _Blank:
    """An empty cell."""

    _instance: _Blank | None = None

    def __new__(cls) -> _Blank:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self) -> str:
        return "BLANK"


BLANK = _Blank()


@dataclass
class RangeValue:
    """A rectangle of values (row-major); only functions take it."""

    rows: list[list[Any]]

    @property
    def height(self) -> int:
        return len(self.rows)

    @property
    def width(self) -> int:
        return len(self.rows[0]) if self.rows else 0

    def cells(self) -> list[Any]:
        return [v for row in self.rows for v in row]


Scalar = Union[float, str, bool, _Blank, ErrorValue]  # noqa: UP007
Value = Union[Scalar, RangeValue]  # noqa: UP007

_FIFTEEN = Context(prec=15, rounding=ROUND_HALF_UP)
NUMERIC_TEXT = re.compile(r"[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)([eE][+-]?[0-9]+)?")


def is_number(value: Any) -> bool:
    return type(value) is float


def is_error(value: Any) -> bool:
    return isinstance(value, ErrorValue)


def round15(x: float) -> float:
    """Finite ``x`` rounded to 15 significant digits, ties away from zero; ``-0`` → 0 (spec §4)."""
    if x == 0:
        return 0.0
    return float(_FIFTEEN.create_decimal_from_float(x))


def finite(x: float) -> float | ErrorValue:
    """``x``, or ``#NUM!`` when it overflowed (spec §3)."""
    return x if math.isfinite(x) else ErrorValue(NUM)


def digits_of(x: float) -> tuple[bool, str, int]:
    """``(negative, digits, e)`` of the 15-digit form ``±d.ddd × 10^e`` (digits without trailing
    zeros; x ≠ 0)."""
    d = _FIFTEEN.create_decimal_from_float(x)
    sign, digit_tuple, exponent = d.as_tuple()
    digits = "".join(str(n) for n in digit_tuple)
    e = len(digits) + int(exponent) - 1
    digits = digits.rstrip("0") or "0"
    return bool(sign), digits, e


def number_to_text(x: float) -> str:
    """Spec §4: positional for -10 < e < 15, else ``1.5E+15``."""
    if x == 0:
        return "0"
    negative, digits, e = digits_of(x)
    if -10 < e < 15:
        if e >= 0:
            whole = digits[: e + 1].ljust(e + 1, "0")
            frac = digits[e + 1 :]
        else:
            whole, frac = "0", "0" * (-e - 1) + digits
        text = whole + ("." + frac if frac else "")
    else:
        mantissa = digits[0] + ("." + digits[1:] if len(digits) > 1 else "")
        text = f"{mantissa}E{'+' if e >= 0 else '-'}{abs(e):02d}"
    return ("-" if negative else "") + text


def round_half_away(x: float, places: int) -> float | ErrorValue:
    """ROUND (spec §4, §7): decimal digits of the 15-digit value, half away from zero."""
    if x == 0:
        return 0.0
    negative, digits, e = digits_of(x)
    keep = e + 1 + places  # digits kept before the rounding point
    if keep >= len(digits):
        return x
    if keep < 0:
        return 0.0
    kept = digits[:keep]
    number = int(kept) if kept else 0
    if digits[keep] >= "5":
        number += 1
    result = float(f"{'-' if negative else ''}{number}e{e + 1 - keep}")
    return 0.0 if result == 0 else result


def text_to_number(text: str) -> float | ErrorValue:
    trimmed = text.strip(" ")
    if not NUMERIC_TEXT.fullmatch(trimmed):
        return ErrorValue(VALUE)
    number = float(trimmed)
    return number if math.isfinite(number) else ErrorValue(NUM)


def to_number(value: Any) -> float | ErrorValue:
    if type(value) is float:
        return value
    if isinstance(value, ErrorValue):
        return value
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if value is BLANK:
        return 0.0
    if isinstance(value, str):
        return text_to_number(value)
    return ErrorValue(VALUE)


def to_text(value: Any) -> str | ErrorValue:
    if isinstance(value, str):
        return value
    if isinstance(value, ErrorValue):
        return value
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if type(value) is float:
        return number_to_text(value)
    if value is BLANK:
        return ""
    return ErrorValue(VALUE)


def to_bool(value: Any) -> bool | ErrorValue:
    if isinstance(value, bool):
        return value
    if isinstance(value, ErrorValue):
        return value
    if type(value) is float:
        return value != 0
    if value is BLANK:
        return False
    if isinstance(value, str):
        upper = value.upper()
        if upper in ("TRUE", "FALSE"):
            return upper == "TRUE"
    return ErrorValue(VALUE)


def _rank(value: Any) -> int:
    if isinstance(value, bool):
        return 2
    if isinstance(value, str):
        return 1
    return 0


def compare(a: Any, b: Any) -> int:
    """-1 / 0 / 1 (spec §3): blanks take the other side's type; number < text < boolean; text
    case-insensitive. Callers handle errors first."""
    if a is BLANK and b is BLANK:
        return 0
    if a is BLANK:
        a = _blank_like(b)
    if b is BLANK:
        b = _blank_like(a)
    ra, rb = _rank(a), _rank(b)
    if ra != rb:
        return -1 if ra < rb else 1
    if ra == 1:
        a, b = a.lower(), b.lower()
    elif ra == 0:
        a, b = round15(a), round15(b)
    if a == b:
        return 0
    return -1 if a < b else 1


def _blank_like(other: Any) -> Any:
    if isinstance(other, bool):
        return False
    if isinstance(other, str):
        return ""
    return 0.0


def to_json(value: Any) -> Any:
    """A final value as stored (``v``) and in the vectors: number / text / boolean / error."""
    if isinstance(value, ErrorValue):
        out: dict[str, Any] = {"error": value.code}
        if value.path is not None:
            out["path"] = list(value.path)
        return out
    if type(value) is float and value.is_integer() and abs(value) < 2**53:
        return int(value)
    return value


def from_json(value: Any) -> Any:
    """A stored literal or cached value as an engine value."""
    if isinstance(value, bool | str):
        return value
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, dict) and "error" in value:
        return ErrorValue(str(value["error"]))
    return BLANK
