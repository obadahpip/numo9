"""N-04-T08 — Quebec contributions: QPP + QPP2 (6.3 % / 4 %), QC EI 1.30 %, QPIP 0.430 % /
0.602 % to 103,000.

Acceptance (unit): Quebec fixtures pass. Figures from the seeded 2026 editions (Plan §1.7): QPP
maximum 4,479.30, QPP2 416.00, QC EI maximum 895.70, QPIP maxima 442.90 / 620.06.
"""

from __future__ import annotations

import datetime as dt
import io
from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import call_command

from numo9.payroll import constants as constants_module
from numo9.payroll.constants import PayrollConstants, constants_for
from numo9.payroll.statutory.dto import YTD, CalcInput, CalcResult, Exemptions, GrossBases
from numo9.payroll.statutory.engine import calculate_line

D = Decimal
PAY = dt.date(2026, 6, 12)


@pytest.fixture
def editions(db: Any) -> None:
    constants_module.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())


@pytest.fixture
def qc(editions: None) -> PayrollConstants:
    return constants_for(PAY, "QC")


def line(pay: str, province: str = "QC", **fields: Any) -> CalcInput:
    ytd = fields.pop("ytd", {})
    exemptions = fields.pop("exemptions", {})
    amount = D(pay)
    return CalcInput(
        pay_date=PAY,
        province=province,
        quebec=province == "QC",
        periods=26,
        gross=GrossBases(
            taxable_federal=amount,
            taxable_provincial=amount,
            pensionable=amount,
            insurable=amount,
            qpip_insurable=amount if province == "QC" else D("0"),
        ),
        exemptions=Exemptions(**exemptions),
        ytd=_ytd(ytd),
    )


def _ytd(values: dict[str, str]) -> YTD:
    found: dict[str, Any] = {k: D(v) for k, v in values.items()}
    return replace(YTD(tax_year=2026), **found)


def calc(inputs: CalcInput, constants: PayrollConstants) -> CalcResult:
    return calculate_line(inputs, constants)


def test_quebec_constants_are_the_qpp_and_quebec_ei(qc: PayrollConstants) -> None:
    assert (qc.pension.plan, qc.pension.rate, qc.pension.max_contribution) == (
        "QPP",
        D("0.063"),
        D("4479.30"),
    )
    assert (qc.ei.rate, qc.ei.max_premium) == (D("0.013"), D("895.70"))
    assert qc.qpip is not None and qc.qpip.max_insurable == D("103000")


def test_bi_weekly_quebec_fixture(qc: PayrollConstants) -> None:
    result = calc(line("2615.38"), qc)
    c = result.contributions
    # QPP 0.063 × (2,615.38 − 134.61) = 156.2885 → 156.29
    assert (c.plan, c.pension, c.pension_employer) == ("QPP", D("156.29"), D("156.29"))
    assert c.pension2 == 0
    # QC EI 0.013 × 2,615.38 = 33.9999 → 34.00; employer × 1.4 = 47.60
    assert (c.ei, c.ei_employer) == (D("34.00"), D("47.60"))
    # QPIP 0.0043 × 2,615.38 = 11.2461 → 11.25; employer 0.00602 × 2,615.38 = 15.7446 → 15.74
    assert (c.qpip, c.qpip_employer) == (D("11.25"), D("15.74"))
    codes = {code for _k, code, _a in result.items()}
    assert {"qpp", "ei", "qpip", "qpp_employer", "ei_employer", "qpip_employer"} <= codes
    assert not codes & {"cpp", "cpp2", "cpp_employer"}
    assert result.trace.value("QC", "qpp") == D("156.29")


def test_monthly_quebec_fixture(qc: PayrollConstants) -> None:
    inputs = line("6000.00")
    inputs = replace(inputs, periods=12)
    c = calc(inputs, qc).contributions
    # QPP 0.063 × (6,000.00 − 291.66) = 359.6254 → 359.63; EI 78.00; QPIP 25.80 / 36.12
    assert (c.pension, c.ei, c.qpip, c.qpip_employer) == (
        D("359.63"),
        D("78.00"),
        D("25.80"),
        D("36.12"),
    )


def test_qpp_and_qpp2_maxima_mid_run(qc: PayrollConstants) -> None:
    c = calc(line("3000.00", ytd={"qpp": "4450.00", "pensionable": "73000.00"}), qc).contributions
    assert c.pension == D("29.30")  # 4,479.30 − 4,450.00
    assert c.pension2 == D("56.00")  # (76,000 − 74,600) × 4 %
    assert "qpp" in c.maxima_reached and "qpp2" not in c.maxima_reached
    capped = calc(
        line("3000.00", ytd={"qpp": "4479.30", "qpp2": "390.00", "pensionable": "84350.00"}), qc
    ).contributions
    assert (capped.pension, capped.pension2) == (D("0"), D("26.00"))
    assert {"qpp", "qpp2"} <= set(capped.maxima_reached)


def test_quebec_ei_and_qpip_maxima(qc: PayrollConstants) -> None:
    c = calc(
        line("2615.38", ytd={"ei": "880.00", "qpip": "440.00", "qpip_employer": "618.00"}), qc
    ).contributions
    assert (c.ei, c.ei_employer) == (D("15.70"), D("21.98"))  # 895.70 − 880.00
    assert (c.qpip, c.qpip_employer) == (D("2.90"), D("2.06"))
    assert {"ei", "qpip"} <= set(c.maxima_reached)


def test_ei_exempt_owner_still_pays_qpip(qc: PayrollConstants) -> None:
    c = calc(line("2615.38", exemptions={"ei_exempt": True}), qc).contributions
    assert (c.ei, c.ei_employer) == (D("0"), D("0"))
    assert (c.qpip, c.qpip_employer) == (D("11.25"), D("15.74"))


def test_contractor_pays_nothing_in_quebec(qc: PayrollConstants) -> None:
    c = calc(
        line(
            "2615.38",
            exemptions={
                "withhold_pension": False,
                "withhold_ei": False,
                "withhold_tax": False,
                "pension_exempt_reason": "not_withheld",
            },
        ),
        qc,
    ).contributions
    assert {c.pension, c.pension2, c.ei, c.qpip, c.qpip_employer} == {D("0")}


def test_outside_quebec_no_qpip(editions: None) -> None:
    on = constants_for(PAY, "ON")
    c = calc(line("2615.38", province="ON"), on).contributions
    assert (c.plan, c.pension, c.ei, c.qpip) == ("CPP", D("147.61"), D("42.63"), D("0"))
