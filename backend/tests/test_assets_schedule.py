"""I-01-T09: the schedule preview — an asset → its periods with book amortization and CCA.

The pure calculators are tested without a database (fixtures below); ``asset_preview`` with an
organisation's fiscal years."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.assets.book import (
    BookSettings,
    IncompleteSettings,
    Period,
    charge,
    first_month,
    months_before,
    months_in,
)
from numo9.assets.book import schedule as book_schedule
from numo9.assets.schedule import (
    TaxSettings,
    aii_factor,
    asset_preview,
    cca_schedule,
    preview_json,
    schedule_preview,
)

D = Decimal


def years(first: int, count: int) -> list[Period]:
    return [Period(dt.date(y, 1, 1), dt.date(y, 12, 31)) for y in range(first, first + count)]


def class_8(cost: str = "10000.00", **values: object) -> TaxSettings:
    fields: dict[str, object] = {
        "cost": D(cost),
        "class_no": "8",
        "method": "db",
        "rate": D("20"),
        "available_for_use": dt.date(2026, 7, 1),
        **values,
    }
    return TaxSettings(**fields)  # type: ignore[arg-type]


# ---- tax book (the deliverable's acceptance fixture) ---------------------------------------------


def test_class_8_ten_thousand_mid_year_gives_1000_then_1800() -> None:
    rows = cca_schedule(class_8(), years(2026, 5))
    assert [r.cca for r in rows] == [
        D("1000.00"),
        D("1800.00"),
        D("1440.00"),
        D("1152.00"),
        D("921.60"),
    ]
    assert rows[0].ucc_opening == D("0.00") and rows[0].addition == D("10000.00")
    assert rows[0].ucc_closing == D("9000.00")
    assert rows[1].ucc_opening == D("9000.00") and rows[1].ucc_closing == D("7200.00")


def test_half_year_rule_off_aii_and_immediate_expensing() -> None:
    assert cca_schedule(class_8(half_year_rule=False), years(2026, 1))[0].cca == D("2000.00")
    # AII: 1 × in 2024–2027 (half-year suspended), 1.5 × before 2024.
    assert cca_schedule(class_8(aii=True), years(2026, 1))[0].cca == D("2000.00")
    before = class_8(aii=True, available_for_use=dt.date(2022, 3, 1))
    assert cca_schedule(before, years(2022, 1))[0].cca == D("3000.00")
    after = class_8(aii=True, available_for_use=dt.date(2028, 3, 1))
    assert cca_schedule(after, years(2028, 1))[0].cca == D("1000.00")
    assert aii_factor(dt.date(2028, 1, 1)) is None
    full = cca_schedule(class_8(immediate_expensing=True), years(2026, 2))
    assert [r.cca for r in full] == [D("10000.00"), D("0.00")]


def test_class_12_never_below_zero_and_10_1_cost_limit() -> None:
    tools = cca_schedule(class_8("800.00", class_no="12", rate=D("100")), years(2026, 3))
    assert [r.cca for r in tools] == [D("400.00"), D("400.00"), D("0.00")]
    car = cca_schedule(
        class_8("52000.00", class_no="10.1", rate=D("30"), cost_cap=D("39000.00")), years(2026, 2)
    )
    assert car[0].addition == D("39000.00")
    assert [r.cca for r in car] == [D("5850.00"), D("9945.00")]


def test_class_13_straight_line_over_the_lease_and_short_year() -> None:
    lease = class_8("50000.00", class_no="13", method="sl", rate=None, term_months=120)
    rows = cca_schedule(lease, years(2026, 3))
    assert [r.cca for r in rows] == [D("2500.00"), D("5000.00"), D("5000.00")]
    # A lease under 5 years is taken as 5 years.
    short_lease = class_8("50000.00", class_no="13", method="sl", rate=None, term_months=24)
    assert cca_schedule(short_lease, years(2026, 1))[0].cca == D("5000.00")
    # A short first tax year (1 Jul – 31 Dec: 184 days) prorates the CCA.
    short = Period(dt.date(2026, 7, 1), dt.date(2026, 12, 31))
    assert cca_schedule(class_8(), [short])[0].cca == D("504.11")


def test_tax_settings_need_a_rate_for_declining_balance() -> None:
    with pytest.raises(IncompleteSettings) as missing:
        class_8(rate=None)
    assert missing.value.fields == ("cca_class",)
    with pytest.raises(ValueError):
        cca_schedule(class_8(available_for_use=dt.date(2025, 1, 1)), years(2026, 1))


# ---- accounting book (shared with I-02) ---------------------------------------------------------


def sl(**values: object) -> BookSettings:
    fields: dict[str, object] = {
        "cost": D("10000.00"),
        "residual": D("0.00"),
        "method": "sl",
        "life_months": 84,
        "in_service_date": dt.date(2026, 7, 1),
        **values,
    }
    return BookSettings(**fields)  # type: ignore[arg-type]


def test_months_and_conventions() -> None:
    assert first_month(dt.date(2026, 7, 20)) == dt.date(2026, 7, 1)
    assert first_month(dt.date(2026, 7, 15), "half_month") == dt.date(2026, 7, 1)
    assert first_month(dt.date(2026, 7, 16), "half_month") == dt.date(2026, 8, 1)
    first = dt.date(2026, 7, 1)
    assert months_in(years(2026, 1)[0], first) == 6
    assert months_in(years(2025, 1)[0], first) == 0
    assert months_in(Period(dt.date(2026, 7, 1), dt.date(2026, 7, 31)), first) == 1
    assert months_before(dt.date(2027, 1, 1), first) == 6
    assert months_before(dt.date(2026, 7, 15), first) == 1


def test_straight_line_totals_cost_less_residual_with_rounding_in_the_last_period() -> None:
    settings = sl(residual=D("1000.00"), life_months=36, cost=D("10000.00"))
    months = [
        Period(
            dt.date(2026, 7, 1) if i == 0 else dt.date(2026 + i, 1, 1), dt.date(2026 + i, 12, 31)
        )
        for i in range(5)
    ]
    rows = book_schedule(settings, months)
    assert [r.charge for r in rows] == [
        D("1500.00"),
        D("3000.00"),
        D("3000.00"),
        D("1500.00"),
        D("0.00"),
    ]
    assert rows[-1].closing_nbv == D("1000.00")  # never below residual
    odd = book_schedule(sl(cost=D("1000.00"), life_months=7), years(2026, 2))
    assert sum(r.charge for r in odd) == D("1000.00")
    assert [r.months for r in odd] == [6, 12]
    assert odd[0].charge == D("857.14") and odd[1].charge == D("142.86")


def test_straight_line_with_opening_accumulated_spreads_over_the_life_left() -> None:
    # In service Jan 2024, 60 months; 3,000 brought in at 1 Jan 2026 (24 months elapsed).
    settings = sl(cost=D("10000.00"), life_months=60, in_service_date=dt.date(2024, 1, 1))
    rows = book_schedule(settings, years(2026, 4), D("3000.00"))
    assert [r.charge for r in rows] == [D("2333.33"), D("2333.34"), D("2333.33"), D("0.00")]
    assert rows[0].opening_nbv == D("7000.00") and rows[2].closing_nbv == D("0.00")


def test_declining_balance_on_opening_value_and_residual_floor() -> None:
    settings = BookSettings(
        cost=D("10000.00"),
        residual=D("6000.00"),
        method="db",
        rate=D("30"),
        in_service_date=dt.date(2026, 4, 10),
        convention="half_month",
    )
    rows = book_schedule(settings, years(2026, 3))
    # 2026: 9 months (Apr…Dec) × 30 % of 10,000 → 2,250; 2027: 30 % of 7,750 → 2,325 but only
    # 1,750 left above the residual; then nothing.
    assert [r.charge for r in rows] == [D("2250.00"), D("1750.00"), D("0.00")]
    assert rows[-1].closing_nbv == D("6000.00")
    assert charge(settings, Period(dt.date(2026, 4, 1), dt.date(2026, 4, 30))) == D("250.00")


def test_book_settings_name_what_is_missing() -> None:
    with pytest.raises(IncompleteSettings) as missing:
        sl(life_months=None)
    assert missing.value.fields == ("useful_life_months",)
    with pytest.raises(IncompleteSettings):
        BookSettings(cost=D("1"), residual=D("0"), method="db", in_service_date=dt.date(2026, 1, 1))


def test_preview_puts_both_books_side_by_side_and_names_missing_fields() -> None:
    preview = schedule_preview(sl(), class_8(), years(2026, 2))
    first, second = preview.rows
    assert (first.book_charge, first.cca) == (D("714.29"), D("1000.00"))
    assert (second.book_charge, second.cca) == (D("1428.57"), D("1800.00"))
    assert preview.total_cca == D("2800.00")
    partial = schedule_preview(None, class_8(), years(2026, 2), problems={"book": ("cost",)})
    assert partial.rows[0].book_charge is None and partial.rows[0].cca == D("1000.00")
    body = preview_json(partial)
    assert body["problems"] == {"book": ["cost"]}
    assert body["rows"][0]["book_charge"] is None and body["rows"][1]["cca"] == "1800.00"
    # Tax periods before the addition year are allowed: empty CCA there.
    early = schedule_preview(None, class_8(), years(2025, 2))
    assert [r.cca for r in early.rows] == [D("0.00"), D("1000.00")]


# ---- from a FixedAsset ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_asset_preview_of_a_class_8_asset_over_five_fiscal_years() -> None:
    from numo9.assets.models import CCAClass
    from numo9.orgsettings.service import get_settings
    from numo9.tenancy.context import org_context

    from .asset_helpers import fixed_asset, org_with_chart

    org = org_with_chart()
    with org_context(org):
        settings = get_settings(org)
        settings.fye_month, settings.fye_day = 12, 31
        settings.save()
        cca8 = CCAClass.objects.on(dt.date(2026, 7, 1)).get(class_no="8")
    asset = fixed_asset(org, cca_class=cca8)
    with org_context(org):
        preview = asset_preview(asset)
    assert len(preview.rows) == 5
    assert preview.rows[0].period == Period(dt.date(2026, 1, 1), dt.date(2026, 12, 31))
    assert [r.cca for r in preview.rows[:2]] == [D("1000.00"), D("1800.00")]
    assert preview.rows[0].book_charge == D("714.29")  # 10,000 over 84 months, 6 months
    assert preview.problems == {}
    # A draft without a class: the tax columns can't be calculated, the book still is.
    draft = fixed_asset(org, number="FA-0100")
    with org_context(org):
        partial = asset_preview(draft)
    assert partial.problems == {"tax": ("cca_class",)}
    assert partial.rows[0].cca is None and partial.rows[0].book_charge == D("714.29")


@pytest.mark.django_db
def test_asset_bought_before_the_start_date_previews_from_the_start() -> None:
    from numo9.assets.models import CCAClass
    from numo9.conversion.services import start_conversion
    from numo9.orgsettings.service import get_settings
    from numo9.tenancy.context import org_context

    from .asset_helpers import fixed_asset, org_with_chart

    org = org_with_chart()
    with org_context(org):
        settings = get_settings(org)
        settings.fye_month, settings.fye_day = 12, 31
        settings.save()
        cca8 = CCAClass.objects.on(dt.date(2024, 1, 1)).get(class_no="8")
    start_conversion(org, dt.date(2026, 1, 1), user=None)
    asset = fixed_asset(
        org,
        purchase_date=dt.date(2024, 1, 1),
        in_service_date=dt.date(2024, 1, 1),
        useful_life_months=60,
        opening_accum_dep=D("4000.00"),
        cca_class=cca8,
    )
    with org_context(org):
        preview = asset_preview(asset)
    first = preview.rows[0]
    assert first.period.start == dt.date(2026, 1, 1)
    assert first.book_opening_nbv == D("6000.00") and first.book_charge == D("2000.00")
    # CCA rolled forward from 2024: 1,000 (2024), 1,800 (2025), then 2026 on UCC 7,200.
    assert (first.ucc_opening, first.cca) == (D("7200.00"), D("1440.00"))
