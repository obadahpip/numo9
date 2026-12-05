"""N-01-T03 — year-boundary rule: the tax year is the pay date's year, never the work period's.

Work in December 2025 paid in January 2026 → 2026 constants (and 2026 year-to-date maxima);
paid on 31 December → 2025. A January pay date with only the previous year's tables loaded is
refused, never computed with last year's figures. Quebec gets both federal and Quebec figures of
the pay date's year.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core.cache import cache

from numo9.payroll.activation import activate_edition
from numo9.payroll.constants import clear_cache, constants_for
from numo9.payroll.editions import upload_edition
from numo9.payroll.models import PayrollEdition, PayrollError
from tests.payroll_helpers import payload_bytes, sample_payload, year_2025_payload

pytestmark = pytest.mark.django_db
D = dt.date


@pytest.fixture(autouse=True)
def _fresh() -> None:
    cache.clear()
    clear_cache()


def load(payload: dict[str, Any]) -> PayrollEdition:
    edition = upload_edition(payload_bytes(payload), "e.json").edition
    assert edition is not None
    return activate_edition(edition)


@pytest.fixture
def both_years() -> None:
    load(year_2025_payload())
    load(sample_payload())


@pytest.mark.usefixtures("both_years")
@pytest.mark.parametrize(
    ("pay_date", "year", "ympe"),
    [
        (D(2025, 12, 31), 2025, "71300"),  # December work paid in December
        (D(2026, 1, 1), 2026, "74600"),
        (D(2026, 1, 2), 2026, "74600"),  # December 2025 work paid 2 January 2026
        (D(2026, 1, 9), 2026, "74600"),
    ],
)
def test_pay_date_decides_the_tax_year(pay_date: dt.date, year: int, ympe: str) -> None:
    constants = constants_for(pay_date, "ON")
    assert constants.tax_year == year
    assert constants.pension.ympe == Decimal(ympe)


@pytest.mark.usefixtures("both_years")
def test_year_to_date_maxima_restart_with_the_new_year() -> None:
    december = constants_for(D(2025, 12, 26), "ON")
    january = constants_for(D(2026, 1, 2), "ON")
    assert december.pension.max_contribution == Decimal("4034.10")
    assert january.pension.max_contribution == Decimal("4230.45")
    assert december.edition_id != january.edition_id


@pytest.mark.usefixtures("both_years")
def test_quebec_gets_federal_and_quebec_figures_of_the_pay_year() -> None:
    qc = constants_for(D(2026, 1, 2), "QC")
    assert qc.tax_year == 2026 and qc.pension.plan == "QPP"
    assert qc.pension.ympe == Decimal("74600")
    assert qc.federal_brackets[0].rate == Decimal("0.14")
    assert qc.qpip is not None


def test_january_pay_date_without_the_new_year_tables_is_refused() -> None:
    load(year_2025_payload())  # 2025 edition, open-ended
    with pytest.raises(PayrollError) as caught:
        constants_for(D(2026, 1, 2), "ON")
    error = caught.value.error_dict["pay_date"][0]
    assert error.code == "payroll.constants.tax_year"
    assert constants_for(D(2025, 12, 31), "ON").tax_year == 2025
