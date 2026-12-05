"""N-01-T02 — ``constants_for(pay_date, jurisdiction)`` via the edition resolver, cached per
edition. Acceptance: the pay date's tax year selects the constants. N-01-T03 adds the
year-boundary cases (tests/test_payroll_constants_year_boundary.py).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext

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


def test_pay_date_tax_year_selects_the_constants() -> None:
    load(year_2025_payload())
    load(sample_payload())
    assert constants_for(D(2025, 6, 15), "ON").pension.ympe == Decimal("71300")
    assert constants_for(D(2026, 6, 15), "ON").pension.ympe == Decimal("74600")
    assert constants_for(D(2026, 6, 15), "ON").tax_year == 2026


def test_quebec_flag_defaults_from_the_province_and_can_be_forced() -> None:
    load(sample_payload())
    assert constants_for(D(2026, 3, 1), "QC").pension.plan == "QPP"
    assert constants_for(D(2026, 3, 1), "ON").pension.plan == "CPP"
    assert constants_for(D(2026, 3, 1), "ON", quebec=True).pension.plan == "QPP"


def test_built_constants_are_cached_per_edition() -> None:
    load(sample_payload())
    first = constants_for(D(2026, 3, 1), "ON")
    with CaptureQueriesContext(connection) as queries:
        again = constants_for(D(2026, 5, 1), "ON")
        constants_for(D(2026, 3, 1), "ON")
    assert again is first  # same edition → same object
    # resolver look-up of the new date + the edition row per call; the figures (6 tables) are
    # not read again
    assert len(queries) <= 3


def test_no_tables_for_the_pay_date() -> None:
    with pytest.raises(PayrollError) as caught:
        constants_for(D(2026, 3, 1), "ON")
    assert caught.value.error_dict["pay_date"][0].code == "payroll.edition.none"


def test_federal_is_not_a_province_of_employment() -> None:
    with pytest.raises(PayrollError) as caught:
        constants_for(D(2026, 3, 1), "FED")
    assert caught.value.error_dict["province"][0].code == "payroll.constants.province"
