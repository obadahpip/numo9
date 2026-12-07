"""O-04-T06 — corporate instalments and balance due from G-08; T2 filing six months after the
year end. Acceptance: a fixture with a 31 December year end has its T2 due 30 June."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.deadlines.generators import Context, corporate
from numo9.tax.registrations import create_registration
from numo9.taxpayments.downstream import deadline_key
from numo9.taxpayments.models import TaxObligation
from numo9.taxpayments.obligations import refresh
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.deadline_helpers import seeded  # noqa: F401 - fixture
from tests.taxpayment_helpers import confirmed_computation

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("seeded")]

day = dt.date
TODAY = day(2026, 6, 15)


def _corporation(name: str, **settings: Any) -> Organisation:
    from numo9.orgsettings.service import get_settings

    org = Organisation.objects.create(name=name)
    with org_context(org):
        current = get_settings(org)
        current.structure = "corporation"
        for key, value in settings.items():
            setattr(current, key, value)
        current.save()
    return org


def _plan(org: Organisation, today: dt.date = TODAY) -> list[Any]:
    with org_context(org):
        return corporate(Context.of(org, today))


def _dates(rows: list[Any], type_: str) -> list[tuple[str, str]]:
    return sorted(
        (r.period_end.isoformat(), r.due_date.isoformat()) for r in rows if r.type == type_
    )


def test_fye_31_december_t2_due_30_june() -> None:
    org = _corporation("Northwind Ltd.")
    rows = _plan(org)
    assert ("2025-12-31", "2026-06-30") in _dates(rows, "t2")
    assert _dates(rows, "t2") == [
        ("2024-12-31", "2025-06-30"),
        ("2025-12-31", "2026-06-30"),
        ("2026-12-31", "2027-06-30"),
    ]
    # no computation: balance due estimated with G-08's rule (CCPC: three months)
    assert ("2025-12-31", "2026-03-31") in _dates(rows, "corp_balance_due")
    estimated = next(r for r in rows if r.type == "corp_balance_due")
    assert estimated.details["estimated"] is True and estimated.amount is None
    assert not [r for r in rows if r.type == "corp_instalment"]


def test_other_year_end_and_non_ccpc() -> None:
    from numo9.corptax.models import TaxProfile

    org = _corporation("Birch Holdings Inc.", fye_month=3, fye_day=31)
    with org_context(org):
        TaxProfile.objects.create(organisation=org, ccpc=False)
    rows = _plan(org)
    t2 = next(r for r in rows if r.type == "t2" and r.period_end == day(2026, 3, 31))
    assert t2.due_date == day(2026, 10, 1)  # 31 Mar → 30 Sep (NDTR), rolled to 1 Oct
    assert t2.nominal_due_date == day(2026, 9, 30)
    assert t2.period_start == day(2025, 4, 1)
    balance = next(
        r for r in rows if r.type == "corp_balance_due" and r.period_end == day(2026, 3, 31)
    )
    assert balance.nominal_due_date == day(2026, 5, 31)  # two months (not a CCPC)
    assert balance.due_date == day(2026, 6, 1)


def test_confirmed_computation_gives_balance_and_instalments_with_g09_keys() -> None:
    org = _corporation("Maple & Pine Supply Co.")
    create_registration(org, type="rc", number="123456782RC0001", effective_from=day(2020, 1, 1))
    confirmed_computation(org)  # 2026: total 12,000, balance due 31 Mar 2027, 4 × 3,000 in 2027
    rows = _plan(org, day(2026, 12, 15))
    balance = next(r for r in rows if r.type == "corp_balance_due" and r.period_end.year == 2026)
    assert (balance.due_date, balance.amount, balance.details["estimated"]) == (
        day(2027, 3, 31),
        Decimal("12000.00"),
        False,
    )
    instalments = sorted((r.due_date, r.amount) for r in rows if r.type == "corp_instalment")
    assert instalments == [
        (day(2027, 3, 31), Decimal("3000.00")),
        (day(2027, 6, 30), Decimal("3000.00")),
        (day(2027, 10, 1), Decimal("3000.00")),  # 30 Sep 2027 is NDTR
        (day(2027, 12, 31), Decimal("3000.00")),
    ]
    refresh(org, ["corporate"])  # G-09's obligations of the same computation
    with org_context(org):
        g09 = {deadline_key(o) for o in TaxObligation.objects.all()}
    mine = {r.natural_key for r in rows if r.type in ("corp_balance_due", "corp_instalment")}
    assert g09 <= mine  # the keys G-09 marks paid are the calendar's keys


def test_not_a_corporation_has_no_corporate_deadlines() -> None:
    org = _corporation("Sole Trader", structure="sole_proprietorship")
    assert _plan(org) == []
