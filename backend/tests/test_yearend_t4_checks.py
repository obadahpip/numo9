"""N-08-T06 — T4 caps and consistency checks against the 2026 editions (seeded T4127 January /
July 2026): MIE 68,900.00, YMPE 74,600.00, CPP 5.95 % max 4,230.45, CPP2 max 416.00, EI 1.63 %
max 1,123.07 (Québec 1.30 % max 895.70), QPP 6.30 % max 4,479.30, QPIP 0.430 % to 103,000.00
(max 442.90).

Acceptance: violations listed — caps (24 ≤ MIE, 26 ≤ YMPE, 56 ≤ QPIP maximum), maxima (16 / 16A /
17 / 17A / 18 / 55), the plan of the province, contributions vs rates × earnings (1.00 rounding
allowance), contributions without earnings, second contributions below the YMPE; no edition → one
warning; the hub shows them as the slip's problems; cancelled slips are not checked.
"""

from __future__ import annotations

import io
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import call_command

from numo9.payroll import constants as constants_module
from numo9.tenancy.context import org_context
from numo9.yearend.models import ReportType
from numo9.yearend.t4_checks import check_slip, check_year
from tests.people_helpers import worker
from tests.yearend_helpers import employer, slip, slip_year

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def editions() -> None:
    constants_module.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = employer()
    return {
        "org": org,
        "year": slip_year(org),
        "maya": worker(org),
        "luc": worker(
            org,
            legal_first_name="Luc",
            legal_last_name="Tremblay",
            email="luc.tremblay@mapleandpine.ca",
            province_of_employment="QC",
        ),
    }


def t4(ctx: dict[str, Any], boxes: dict[str, str], *, who: str = "maya", province: str = "ON"):  # type: ignore[no-untyped-def]
    return slip(ctx["year"], slip_type="t4", worker=ctx[who], province=province, boxes=boxes)


def codes(found: list[Any]) -> list[tuple[str, str, str]]:
    return [(v.code, v.box, v.severity) for v in found]


CLEAN_ON = {
    "14": "80300.00",
    "16": "4230.45",
    "16A": "416.00",
    "18": "1123.07",
    "22": "15600.00",
    "24": "68900.00",
    "26": "74600.00",
    "44": "200.00",
    "40": "300.00",
}
CLEAN_QC = {
    "14": "30000.00",
    "17": "1700.00",
    "18": "390.00",
    "22": "2500.00",
    "24": "30000.00",
    "26": "30400.00",
    "55": "129.00",
    "56": "30400.00",
}


def test_clean_slips_have_no_violations(editions: None, ctx: dict[str, Any]) -> None:
    assert check_slip(t4(ctx, CLEAN_ON)) == []
    assert check_slip(t4(ctx, CLEAN_QC, who="luc", province="QC")) == []


def test_caps_and_maxima_are_listed_with_the_edition_figures(
    editions: None, ctx: dict[str, Any]
) -> None:
    found = check_slip(
        t4(
            ctx,
            {
                "14": "90000.00",
                "16": "4300.00",
                "16A": "420.00",
                "18": "1130.00",
                "24": "70000.00",
                "26": "75000.00",
            },
        )
    )
    assert codes(found) == [
        ("yearend.t4.box24_over_mie", "24", "error"),
        ("yearend.t4.box26_over_ympe", "26", "error"),
        ("yearend.t4.over_maximum", "16", "error"),
        ("yearend.t4.over_maximum", "16A", "error"),
        ("yearend.t4.over_maximum", "18", "error"),
    ]
    assert [v.limit for v in found] == [
        D("68900.00"),
        D("74600.00"),
        D("4230.45"),
        D("416.00"),
        D("1123.07"),
    ]
    assert found[0].message == (
        "Box 24 (70,000.00) is more than the 2026 maximum MIE (68,900.00). Enter the earnings "
        "up to the maximum."
    )


def test_quebec_caps_maxima_and_the_wrong_plan(editions: None, ctx: dict[str, Any]) -> None:
    quebec = check_slip(
        t4(
            ctx,
            {
                "14": "110000.00",
                "16": "100.00",
                "17": "4500.00",
                "18": "900.00",
                "24": "68900.00",
                "26": "74600.00",
                "55": "450.00",
                "56": "104000.00",
                "17A": "300.00",
            },
            who="luc",
            province="QC",
        )
    )
    assert codes(quebec) == [
        ("yearend.t4.wrong_plan", "16", "error"),
        ("yearend.t4.box56_over_max", "56", "error"),
        ("yearend.t4.over_maximum", "17", "error"),
        ("yearend.t4.over_maximum", "18", "error"),
        ("yearend.t4.over_maximum", "55", "error"),
        ("yearend.t4.over_rate", "18", "warning"),
        ("yearend.t4.over_rate", "55", "warning"),
    ]
    assert [v.limit for v in quebec[1:5]] == [
        D("103000.00"),
        D("4479.30"),
        D("895.70"),
        D("442.90"),
    ]
    ontario = check_slip(t4(ctx, {"14": "1000.00", "17": "50.00", "56": "1000.00"}))
    assert codes(ontario)[:2] == [
        ("yearend.t4.wrong_plan", "17", "error"),
        ("yearend.t4.wrong_plan", "56", "error"),
    ]


def test_contributions_against_rates_and_earnings(editions: None, ctx: dict[str, Any]) -> None:
    # 5.95 % × 10,000.00 = 595.00 (+ 1.00 allowance); 1.63 % × 10,000.00 = 163.00
    within = {"14": "10000.00", "16": "595.80", "18": "163.90", "24": "10000.00", "26": "10000.00"}
    assert check_slip(t4(ctx, within)) == []
    over = check_slip(
        t4(
            ctx,
            {"14": "10000.00", "16": "1000.00", "18": "200.00", "24": "10000.00", "26": "10000.00"},
            who="luc",
        )
    )
    assert codes(over) == [
        ("yearend.t4.over_rate", "16", "warning"),
        ("yearend.t4.over_rate", "18", "warning"),
    ]
    assert [v.limit for v in over] == [D("595.00"), D("163.00")]
    assert "more than 5.95 % of box 26 (595.00)" in over[0].message
    missing = check_slip(
        t4(ctx, {"14": "10000.00", "18": "163.00", "16A": "10.00", "26": "10000.00"}, province="BC")
    )
    assert codes(missing) == [
        ("yearend.t4.missing_earnings", "24", "warning"),
        ("yearend.t4.second_below_ympe", "16A", "warning"),
    ]


def test_without_an_edition_one_warning_and_the_plan_still_checked(ctx: dict[str, Any]) -> None:
    constants_module.clear_cache()
    found = check_slip(t4(ctx, {"14": "1000.00", "17": "50.00"}))
    assert codes(found) == [
        ("yearend.t4.wrong_plan", "17", "error"),
        ("yearend.t4.no_edition", "", "warning"),
    ]


def test_year_check_hub_problems_and_cancelled_slips(editions: None, ctx: dict[str, Any]) -> None:
    from numo9.yearend.hub import slip_json

    bad = t4(ctx, {**CLEAN_ON, "24": "70000.00"})
    t4(ctx, CLEAN_QC, who="luc", province="QC")
    assert codes(check_year(ctx["year"])) == [("yearend.t4.box24_over_mie", "24", "error")]
    problems = [p["code"] for p in slip_json(bad)["problems"]]
    assert "yearend.t4.box24_over_mie" in problems
    with org_context(ctx["org"]):
        bad.report_type = ReportType.CANCELLED
        assert check_slip(bad) == []
    assert all(isinstance(v.as_dict()["message"], str) for v in check_year(ctx["year"]))
