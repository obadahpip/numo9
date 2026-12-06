"""N-08-T12 — T5 box mapping: eligible dividends 24 / 25 / 26, other than eligible 10 / 11 / 12
with the gross-up and credit rates from versioned data, interest 13.

Acceptance: fixture boxes correct (per recipient, from the worksheet). Also: the CRA $100 example,
rounding, a year without rates named, slips written per recipient with sources and details,
unassigned payments counted, rebuild updates / removes, only while the year is open.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.tenancy.context import org_context
from numo9.yearend.models import (
    Slip,
    SlipType,
    SlipYearStatus,
    T5Payment,
    T5Recipient,
    YearendError,
)
from numo9.yearend.summaries import compute_summary
from numo9.yearend.t5_slips import build_t5_slips, dividend_rates, rates_version, t5_boxes
from tests.yearend_helpers import employer, slip_year

pytestmark = pytest.mark.django_db
D = Decimal


def test_cra_example_and_rates() -> None:
    assert t5_boxes({"eligible_dividend": D("100")}, 2026) == {
        "24": D("100.00"),
        "25": D("138.00"),
        "26": D("20.73"),
    }
    assert t5_boxes({"other_dividend": D("100")}, 2026) == {
        "10": D("100.00"),
        "11": D("115.00"),
        "12": D("10.38"),
    }
    assert t5_boxes({"interest": D("12.345")}, 2026) == {"13": D("12.35")}
    rates = dividend_rates(2026)
    assert rates["eligible"].gross_up == D("0.38") and rates["other"].credit_rate == D("0.090301")
    assert rates_version() == 1


def test_a_year_without_rates_is_named() -> None:
    with pytest.raises(YearendError) as error:
        t5_boxes({"eligible_dividend": D("1")}, 2031)
    assert next(iter(error.value.error_dict.values()))[0].code == "yearend.t5.no_rates"
    assert t5_boxes({"interest": D("5")}, 2031) == {"13": D("5.00")}  # interest needs no rate


def recipient(org: Any, **fields: Any) -> T5Recipient:
    with org_context(org):
        row = T5Recipient(organisation=org, **fields)
        row.save()
        return row


def pay(org: Any, who: T5Recipient | None, kind: str, amount: str, day: dt.date) -> T5Payment:
    with org_context(org):
        row = T5Payment(
            organisation=org,
            tax_year=day.year,
            date=day,
            kind=kind,
            amount=D(amount),
            recipient=who,
        )
        row.save()
        return row


def test_fixture_recipients_get_their_boxes() -> None:
    org = employer()
    maya = recipient(org, recipient_type="1", last_name="Chen", first_name="Maya", sin="046454286")
    northern = recipient(
        org, recipient_type="3", business_name="Northern Holdings Inc.", bn="123456782"
    )
    priya = recipient(
        org,
        recipient_type="2",
        last_name="Nair",
        first_name="Priya",
        second_holder="Arun Nair",
        sin="130692544",
    )
    pay(org, maya, "eligible_dividend", "3000.00", dt.date(2026, 3, 31))
    pay(org, maya, "eligible_dividend", "2000.00", dt.date(2026, 9, 30))
    pay(org, maya, "other_dividend", "1000.00", dt.date(2026, 12, 15))
    pay(org, northern, "interest", "420.00", dt.date(2026, 12, 15))
    pay(org, northern, "interest", "80.00", dt.date(2026, 11, 30))
    pay(org, priya, "other_dividend", "250.00", dt.date(2026, 6, 30))
    pay(org, None, "interest", "10.00", dt.date(2026, 1, 31))
    pay(org, maya, "eligible_dividend", "999.00", dt.date(2025, 12, 31))  # other year
    year = slip_year(org)
    result = build_t5_slips(year)
    assert (result.created, result.updated, result.removed, result.unassigned) == (3, 0, 0, 1)
    with org_context(org):
        by = {s.recipient_id: s for s in Slip.objects.filter(slip_type=SlipType.T5)}
    assert by[maya.pk].boxes == {
        "10": "1000.00",
        "11": "1150.00",
        "12": "103.85",
        "24": "5000.00",
        "25": "6900.00",
        "26": "1036.37",
    }
    assert list(by[maya.pk].boxes) == ["10", "11", "12", "24", "25", "26"]
    assert by[northern.pk].boxes == {"13": "500.00"}
    assert by[priya.pk].boxes == {"10": "250.00", "11": "287.50", "12": "25.96"}
    assert by[maya.pk].details == {"recipient_type": "1", "currency": "CAD", "rates_version": 1}
    assert by[maya.pk].holder_key == f"t5recipient:{maya.pk}" and len(by[maya.pk].sources) == 3
    # the Summary ties to the slips (N-08-T13 adds its lines)
    assert compute_summary(year, SlipType.T5).totals["13"] == D("500.00")
    # rebuild: unchanged → nothing; a recipient with nothing left loses its slip
    assert build_t5_slips(year).updated == 0
    with org_context(org):
        T5Payment.objects.filter(recipient=priya).update(
            deleted_at=dt.datetime(2026, 12, 1, tzinfo=dt.UTC)
        )
    assert build_t5_slips(year).removed == 1


def test_only_an_open_year_is_rebuilt() -> None:
    org = employer()
    year = slip_year(org)
    with org_context(org):
        year.transition(SlipYearStatus.REVIEWED)
    with pytest.raises(YearendError):
        build_t5_slips(year)
