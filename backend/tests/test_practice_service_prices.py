"""O-01-T04 — ``ServicePrice``: effective-dated prices with a no-overlap exclusion constraint.

Acceptance: overlapping price rows of one service are rejected by the database (IntegrityError);
adjacent rows, other services and deleted rows don't clash; amounts are ≥ 0.00 with two decimals,
in CAD; a range never ends before it starts.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.practice.models import Service, ServicePrice
from tests.practice_helpers import service
from tests.workspace_helpers import practice

pytestmark = pytest.mark.django_db

D = dt.date


def _price(
    svc: Service, amount: str, start: dt.date, end: dt.date | None = None, **kw: Any
) -> ServicePrice:
    row = ServicePrice(
        practice=svc.practice,
        service=svc,
        amount=Decimal(amount),
        effective_from=start,
        effective_to=end,
        **kw,
    )
    row.save()
    return row


def _refused(
    svc: Service, amount: str, start: dt.date, end: dt.date | None = None, **kw: Any
) -> None:
    with transaction.atomic(), pytest.raises(IntegrityError):
        _price(svc, amount, start, end, **kw)


@pytest.fixture
def svc() -> Service:
    return service(practice("Lakeview CPA"))


def test_overlapping_prices_are_rejected_by_the_database(svc: Service) -> None:
    _price(svc, "350.00", D(2026, 1, 1), D(2026, 12, 31))
    _refused(svc, "375.00", D(2026, 12, 31))  # one shared day (both ends inclusive)
    _refused(svc, "375.00", D(2026, 6, 1), D(2026, 6, 30))  # inside
    _refused(svc, "375.00", D(2025, 1, 1))  # open-ended, from before
    _price(svc, "375.00", D(2027, 1, 1))  # adjacent: fine
    _refused(svc, "400.00", D(2030, 1, 1))  # the open row covers it


def test_other_services_and_deleted_rows_do_not_clash(svc: Service) -> None:
    first = _price(svc, "350.00", D(2026, 1, 1))
    other = service(svc.practice, "GST/HST return", code="GST-1", billing_type="quarterly")
    _price(other, "175.00", D(2026, 1, 1))
    first.soft_delete()
    _price(svc, "360.00", D(2026, 1, 1))


def test_amount_currency_and_range_rules(svc: Service) -> None:
    _refused(svc, "-0.01", D(2026, 1, 1))
    _refused(svc, "10.00", D(2026, 1, 1), currency="USD")
    _refused(svc, "10.00", D(2026, 2, 1), D(2026, 1, 31))
    free = _price(svc, "0.00", D(2026, 1, 1), D(2026, 1, 31))
    assert free.currency == "CAD"
    free.refresh_from_db()
    assert free.amount == Decimal("0.00")
    assert free.covers(D(2026, 1, 31)) and not free.covers(D(2026, 2, 1))
