"""Locale formatting on CLDR data (X-01-T06, ADR-0021) — ``from numo9.i18n import fmt``.

| | en-CA | fr-CA |
|---|---|---|
| ``fmt.money(1234.56, l)`` | ``$1,234.56`` | ``1 234,56 $`` |
| ``fmt.money(-1234.56, l, accounting=True)`` | ``($1,234.56)`` | ``(1 234,56 $)`` |
| ``fmt.money(1234.56, l, "USD")`` | ``US$1,234.56`` | ``1 234,56 $ US`` |
| ``fmt.decimal(1234.5, l)`` | ``1,234.5`` | ``1 234,5`` |
| ``fmt.percent(0.125, l)`` | ``12.5%`` | ``12,5 %`` |
| ``fmt.date(d, l)`` | ``2026-11-07`` | ``2026-11-07`` |
| ``fmt.date(d, l, "long")`` | ``November 7, 2026`` | ``7 novembre 2026`` |
| ``fmt.time(t, l)`` | ``4:33 p.m.`` | ``16 h 33`` |
| ``fmt.datetime(dt, l, tz)`` | ``November 7, 2026, 4:33 p.m.`` | ``7 novembre 2026, 16 h 33`` |

- Spaces: CLDR uses U+00A0 and U+202F (narrow) differently by version; numbers, amounts and
  percentages here use U+00A0 (no-break space) only; times use plain spaces (``16 h 33``,
  ``4:33 p.m.``), as ``Intl.DateTimeFormat`` writes them — the same as ``@numo9/i18n-format``
  (X-01-T07). Both are checked against ``packages/i18n-format/i18n_format_cases.json``.
- Amounts are rounded half-up to the currency's minor unit before formatting (accounting
  rounding, never banker's rounding); a negative amount that rounds to zero prints as zero.
- Time: 24 h in French and 12 h in English by default (the user's ``time_format`` overrides,
  A-02-T01). Never "16:33PM" (gap-44).
- ``parse_decimal`` reads back what ``decimal`` / ``money`` print (round trip).
- ``locale`` accepts any form (``fr-CA``, ``fr_CA``, ``fr-ca``); unsupported → en-CA.
"""

from __future__ import annotations

import datetime as dt
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from babel import dates as babel_dates
from babel import numbers as babel_numbers

from .locale import DEFAULT, normalise_locale

NBSP = " "
NNBSP = " "

_BABEL = {"en-ca": "en_CA", "fr-ca": "fr_CA"}
_TIME_PATTERNS = {
    ("en-ca", "12h"): "h:mm a",
    ("en-ca", "24h"): "HH:mm",
    ("fr-ca", "12h"): "h 'h' mm a",
    ("fr-ca", "24h"): "HH 'h' mm",
}

Number = Decimal | int | float | str


def _locale(locale: str | None) -> str:
    return normalise_locale(locale) or DEFAULT


def _babel(locale: str | None) -> str:
    return _BABEL[_locale(locale)]


def _spaces(text: str) -> str:
    return text.replace(NNBSP, NBSP)


def _decimal(value: Number) -> Decimal:
    if isinstance(value, float):
        return Decimal(repr(value))
    return Decimal(str(value).strip())


def money(
    amount: Number,
    locale: str | None = None,
    currency: str = "CAD",
    *,
    accounting: bool = False,
) -> str:
    code = (currency or "CAD").upper()
    digits = babel_numbers.get_currency_precision(code)
    value = _decimal(amount).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    if value == 0:
        value = abs(value)
    text = babel_numbers.format_currency(
        value,
        code,
        locale=_babel(locale),
        format_type="accounting" if accounting else "standard",
    )
    return _spaces(text)


def decimal(value: Number, locale: str | None = None, max_fraction_digits: int = 4) -> str:
    number = _decimal(value).quantize(
        Decimal(1).scaleb(-max_fraction_digits), rounding=ROUND_HALF_UP
    )
    number = number.normalize() if number != number.to_integral() else number.quantize(Decimal(1))
    text = babel_numbers.format_decimal(number, locale=_babel(locale), decimal_quantization=False)
    return _spaces(text)


def percent(value: Number, locale: str | None = None, max_fraction_digits: int = 2) -> str:
    """``0.125`` → ``12.5%`` / ``12,5 %`` (the value is a ratio)."""
    number = (_decimal(value) * 100).quantize(
        Decimal(1).scaleb(-max_fraction_digits), rounding=ROUND_HALF_UP
    )
    text = babel_numbers.format_percent(
        number / 100, locale=_babel(locale), decimal_quantization=False
    )
    return _spaces(text)


def date(value: dt.date, locale: str | None = None, style: str = "short") -> str:
    """``short``: ISO ``2026-11-07`` (CLDR en-CA / fr-CA); ``long``: ``November 7, 2026`` /
    ``7 novembre 2026``."""
    if style not in ("short", "long"):
        raise ValueError("style must be 'short' or 'long'")
    if isinstance(value, dt.datetime):
        value = value.date()
    return _spaces(babel_dates.format_date(value, style, locale=_babel(locale)))


def time(
    value: dt.time | dt.datetime,
    locale: str | None = None,
    time_format: str = "",
) -> str:
    language = _locale(locale)
    hours = time_format or ("24h" if language == "fr-ca" else "12h")
    if hours not in ("12h", "24h"):
        raise ValueError("time_format must be '12h' or '24h'")
    clock = value.timetz() if isinstance(value, dt.datetime) else value
    text = babel_dates.format_time(
        clock.replace(tzinfo=None), _TIME_PATTERNS[(language, hours)], locale=_babel(locale)
    )
    return _spaces(text)


def datetime(
    value: dt.datetime,
    locale: str | None = None,
    tz: str | dt.tzinfo = "America/Toronto",
    *,
    style: str = "long",
    time_format: str = "",
) -> str:
    """An instant in time zone ``tz``: ``November 7, 2026, 11:33 a.m.`` (naive = UTC)."""
    zone = ZoneInfo(tz) if isinstance(tz, str) else tz
    moment = value if value.tzinfo else value.replace(tzinfo=dt.UTC)
    local = moment.astimezone(zone)
    return f"{date(local.date(), locale, style)}, {time(local, locale, time_format)}"


def parse_decimal(text: str, locale: str | None = None) -> Decimal:
    """Read back a number printed by :func:`decimal` or :func:`money` (currency removed)."""
    cleaned = text.replace(NNBSP, NBSP).strip()
    negative = cleaned.startswith("(") and cleaned.endswith(")")
    cleaned = cleaned.strip("()")
    for token in ("US$", "$ US", "$", "CAD", "USD", "%"):
        cleaned = cleaned.replace(token, "")
    cleaned = cleaned.strip().strip(NBSP)
    value = babel_numbers.parse_decimal(cleaned, locale=_babel(locale), strict=False)
    return -value if negative else value
