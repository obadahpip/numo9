"""T-01-T43 — loader: payroll YTD per employee per box (CPP / CPP2 / EI / QPP / QPIP / tax /
gross) from the client's payroll export into payroll.YtdOpening; the N-04 accumulator adds it,
so the YTD maxima are respected in the next pay run."""

from __future__ import annotations

import datetime as dt
import io
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import call_command

from numo9.payroll import constants as constants_module
from numo9.payroll.constants import constants_for
from numo9.payroll.statutory.dto import CalcInput, Exemptions, GrossBases
from numo9.payroll.statutory.engine import calculate_line
from numo9.payroll.statutory.ytd import ytd_for
from numo9.payroll.ytd_opening import YtdOpening
from numo9.people import td1
from numo9.tenancy.context import org_context
from tests.people_helpers import worker
from tests.xero_dataset import Dataset
from tests.xero_import_helpers import bytes_batch, import_org, parsed_bytes, run_loaders

pytestmark = pytest.mark.django_db
NEXT_PAY = dt.date(2026, 7, 10)


def payroll_file(rows: list[list[str]]) -> bytes:
    header = [
        "Employee",
        "Employee Number",
        "Tax Year",
        "Gross",
        "Pensionable",
        "Insurable",
        "CPP",
        "CPP2",
        "EI",
        "Income Tax",
        "CPP Employer",
        "EI Employer",
    ]
    return Dataset._csv([header, *rows])


@pytest.fixture
def editions(db: Any) -> None:
    constants_module.clear_cache()
    td1.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())


def test_file_is_detected_and_parsed() -> None:
    rows = parsed_bytes(
        "payroll_ytd",
        "ytd.csv",
        payroll_file(
            [
                [
                    "Maya Chen",
                    "E-1",
                    "2026",
                    "80000.00",
                    "80000.00",
                    "68900.00",
                    "4230.45",
                    "0.00",
                    "1123.07",
                    "15000.00",
                    "4230.45",
                    "1572.30",
                ]
            ]
        ),
    )
    assert rows[0]["cpp"] == "4230.45" and rows[0]["employee"] == "Maya Chen"


def test_ytd_maxima_respected_in_the_next_pay_run(editions: None) -> None:
    org = import_org("Maple & Pine Supply Co.")
    maya = worker(org, employee_number="E-1")
    omar = worker(org, legal_first_name="Omar", legal_last_name="Haddad", email="omar@mp.ca")
    data = payroll_file(
        [
            [
                "Maya Chen",
                "E-1",
                "2026",
                "80000.00",
                "80000.00",
                "68900.00",
                "4230.45",
                "0.00",
                "1123.07",
                "15000.00",
                "4230.45",
                "1572.30",
            ],
            [
                "Haddad, Omar",
                "",
                "2026",
                "20000.00",
                "20000.00",
                "20000.00",
                "1000.00",
                "0.00",
                "326.00",
                "2500.00",
                "1000.00",
                "456.40",
            ],
            [
                "Nobody Here",
                "E-9",
                "2026",
                "1.00",
                "1.00",
                "1.00",
                "0.00",
                "0.00",
                "0.00",
                "0.00",
                "0.00",
                "0.00",
            ],
        ]
    )
    batch = bytes_batch(org, [("payroll_ytd", "ytd.csv", data)])
    report = run_loaders(batch, "payroll_ytd")["payroll_ytd"]
    assert report.counts["create"] == 2 and report.counts["reject"] == 1
    assert "Nobody Here" in report.rejects[0]["reason"]
    with org_context(org):
        assert YtdOpening.objects.count() == 2
        ytd = ytd_for(maya, org, NEXT_PAY)
        assert (ytd.cpp, ytd.ei, ytd.pensionable) == (
            Decimal("4230.45"),
            Decimal("1123.07"),
            Decimal("80000.00"),
        )
        assert ytd_for(omar, org, NEXT_PAY).cpp == Decimal("1000.00")
        # Before the as-at date, or another year: nothing added.
        assert ytd_for(maya, org, dt.date(2026, 6, 1)).cpp == Decimal("0")
        pay = Decimal("3076.92")
        result = calculate_line(
            CalcInput(
                pay_date=NEXT_PAY,
                province="ON",
                quebec=False,
                periods=26,
                gross=GrossBases(pensionable=pay, taxable_federal=pay, insurable=pay),
                exemptions=Exemptions(),
                ytd=ytd,
            ),
            constants_for(NEXT_PAY, "ON"),
        )
        assert result.contributions.pension == Decimal("0")  # CPP maximum already reached
        assert result.contributions.ei == Decimal("0")  # EI maximum already reached
        assert "cpp" in result.contributions.maxima_reached
    again = run_loaders(batch, "payroll_ytd")["payroll_ytd"]
    assert (again.counts["create"], again.counts["update"], again.counts["skip"]) == (0, 0, 2)
