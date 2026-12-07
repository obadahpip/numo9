"""numo9.i18n.fmt — locale formatting on Babel / CLDR (X-01-T06, ADR-0021; gap-44).

Acceptance: fmt.money(1234.56, 'fr-CA') == '1 234,56 $' (no-break spaces),
fmt.time(16:33, 'fr-CA') == '16 h 33', en-CA '4:33 p.m.'; Hypothesis round trip.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from numo9.i18n import fmt

NB = " "
D = Decimal


def test_acceptance_money_and_time() -> None:
    assert fmt.money(1234.56, "fr-CA") == f"1{NB}234,56{NB}$"
    assert fmt.time(dt.time(16, 33), "fr-CA") == "16 h 33"
    assert fmt.time(dt.time(16, 33), "en-CA") == "4:33 p.m."


@pytest.mark.parametrize(
    ("call", "en", "fr"),
    [
        (lambda lc: fmt.money(D("1234.56"), lc), "$1,234.56", f"1{NB}234,56{NB}$"),
        (lambda lc: fmt.money(-1234.56, lc), "-$1,234.56", f"-1{NB}234,56{NB}$"),
        (lambda lc: fmt.money(-1234.56, lc, accounting=True), "($1,234.56)", f"(1{NB}234,56{NB}$)"),
        (lambda lc: fmt.money(1234.56, lc, accounting=True), "$1,234.56", f"1{NB}234,56{NB}$"),
        (lambda lc: fmt.money(1234.56, lc, "USD"), "US$1,234.56", f"1{NB}234,56{NB}${NB}US"),
        (lambda lc: fmt.money("2.675", lc), "$2.68", f"2,68{NB}$"),  # half-up, not half-even
        (lambda lc: fmt.money("-0.004", lc), "$0.00", f"0,00{NB}$"),  # never "-$0.00"
        (lambda lc: fmt.money(0, lc), "$0.00", f"0,00{NB}$"),
        (lambda lc: fmt.money(1000000, lc), "$1,000,000.00", f"1{NB}000{NB}000,00{NB}$"),
        (lambda lc: fmt.decimal(1234.5, lc), "1,234.5", f"1{NB}234,5"),
        (lambda lc: fmt.decimal("0.123456", lc), "0.1235", "0,1235"),
        (lambda lc: fmt.decimal(1000, lc), "1,000", f"1{NB}000"),
        (lambda lc: fmt.percent(0.125, lc), "12.5%", f"12,5{NB}%"),
        (lambda lc: fmt.percent("0.05", lc), "5%", f"5{NB}%"),
        (lambda lc: fmt.date(dt.date(2026, 11, 7), lc), "2026-11-07", "2026-11-07"),
        (
            lambda lc: fmt.date(dt.date(2026, 11, 7), lc, "long"),
            "November 7, 2026",
            "7 novembre 2026",
        ),
        (lambda lc: fmt.time(dt.time(9, 5), lc), "9:05 a.m.", "09 h 05"),
        (lambda lc: fmt.time(dt.time(0, 0), lc), "12:00 a.m.", "00 h 00"),
        (lambda lc: fmt.time(dt.time(16, 33), lc, "24h"), "16:33", "16 h 33"),
        (lambda lc: fmt.time(dt.time(16, 33), lc, "12h"), "4:33 p.m.", "4 h 33 p.m."),
    ],
)
def test_formats_per_locale(call: object, en: str, fr: str) -> None:
    assert call("en-CA") == en  # type: ignore[operator]
    assert call("fr-CA") == fr  # type: ignore[operator]


def test_datetime_in_the_organisations_time_zone() -> None:
    moment = dt.datetime(2026, 11, 7, 21, 33, tzinfo=dt.UTC)  # 16:33 in Toronto (EST)
    assert fmt.datetime(moment, "fr-CA") == "7 novembre 2026, 16 h 33"
    assert fmt.datetime(moment, "en-CA") == "November 7, 2026, 4:33 p.m."
    assert fmt.datetime(moment, "en-CA", "America/Regina", style="short") == (
        "2026-11-07, 3:33 p.m."
    )
    # Period end: 23:30 on 31 Dec in Toronto is already 1 Jan in UTC — the local date is shown.
    year_end = dt.datetime(2027, 1, 1, 4, 30, tzinfo=dt.UTC)
    assert fmt.datetime(year_end, "fr-CA", style="short") == "2026-12-31, 23 h 30"


def test_no_narrow_no_break_space_ever() -> None:
    outputs = [
        fmt.money(-1234.56, "fr-CA", accounting=True),
        fmt.percent(0.5, "fr-CA"),
        fmt.time(dt.time(16, 33), "en-CA"),
        fmt.datetime(dt.datetime(2026, 1, 1, tzinfo=dt.UTC), "en-CA"),
    ]
    assert all(" " not in text for text in outputs)


@pytest.mark.parametrize("locale", ["fr_CA", "FR-ca", "fr", "fr-FR"])
def test_locale_forms_are_normalised(locale: str) -> None:
    assert fmt.money(1, locale) == f"1,00{NB}$"


def test_unsupported_locale_formats_in_english() -> None:
    assert fmt.money(1, "de-DE") == "$1.00"


def test_bad_arguments() -> None:
    with pytest.raises(ValueError, match="style"):
        fmt.date(dt.date(2026, 1, 1), "en-CA", "medium")
    with pytest.raises(ValueError, match="time_format"):
        fmt.time(dt.time(1, 0), "en-CA", "36h")


amounts = st.decimals(
    min_value=D("-999999999.99"), max_value=D("999999999.99"), places=2, allow_nan=False
)


@given(amount=amounts, locale=st.sampled_from(["en-CA", "fr-CA"]), accounting=st.booleans())
def test_money_round_trip(amount: Decimal, locale: str, accounting: bool) -> None:
    text = fmt.money(amount, locale, accounting=accounting)
    assert fmt.parse_decimal(text, locale) == (amount if amount != 0 else D("0"))


@given(
    value=st.decimals(min_value=D("-1e9"), max_value=D("1e9"), places=4, allow_nan=False),
    locale=st.sampled_from(["en-CA", "fr-CA"]),
)
def test_decimal_round_trip(value: Decimal, locale: str) -> None:
    assert fmt.parse_decimal(fmt.decimal(value, locale), locale) == value


@given(
    clock=st.times(),
    locale=st.sampled_from(["en-CA", "fr-CA"]),
    hours=st.sampled_from(["12h", "24h"]),
)
def test_time_never_mixes_24h_and_meridiem(clock: dt.time, locale: str, hours: str) -> None:
    text = fmt.time(clock, locale, hours)
    meridiem = text.endswith(("a.m.", "p.m."))
    assert meridiem == (hours == "12h")  # never "16:33PM" (gap-44)
