"""G-07-T01 — GIFI code table seed: code, description, schedule, sign, total flag.

Acceptance: the seed is complete for Schedules 100 and 125 — every published code is there with
its schedule (100 for 1000–3849, 125 for 7000–9999), the sign that reports its ledger balance and
the total flag of the computed lines.
"""

from __future__ import annotations

import pytest
from django.apps import apps

from numo9.ledger import gifi
from numo9.ledger.models import GifiCode, GifiSchedule

pytestmark = pytest.mark.django_db


def test_seed_is_complete_for_schedules_100_and_125() -> None:
    rows = GifiCode.objects.all()
    assert rows.count() == len(gifi.published_rows()) == 766
    balance_sheet = rows.filter(schedule=GifiSchedule.BALANCE_SHEET)
    income = rows.filter(schedule=GifiSchedule.INCOME_STATEMENT)
    assert balance_sheet.count() + income.count() == 766
    assert all(1000 <= int(code) <= 3849 for code in balance_sheet.values_list("code", flat=True))
    assert all(7000 <= int(code) <= 9999 for code in income.values_list("code", flat=True))
    assert balance_sheet.filter(is_summary=True).count() == 21
    assert income.filter(is_summary=True).count() == 13


@pytest.mark.parametrize(
    ("code", "schedule", "sign", "total"),
    [
        ("1001", 100, 1, False),  # cash: debit positive
        ("1063", 100, 1, False),  # allowance for doubtful accounts: a credit balance → negative
        ("1741", 100, 1, False),  # accumulated amortization → negative
        ("2599", 100, 1, True),  # total assets
        ("2621", 100, -1, False),  # trade payables: credit positive
        ("3499", 100, -1, True),  # total liabilities
        ("3500", 100, -1, False),  # common shares
        ("3600", 100, -1, False),  # retained earnings
        ("3640", 100, -1, True),  # total liabilities and shareholder equity
        ("3700", 100, 1, False),  # dividends declared reduce retained earnings
        ("3849", 100, -1, True),
        ("7000", 125, -1, False),  # other comprehensive income
        ("8000", 125, -1, False),  # trade sales
        ("8299", 125, -1, True),
        ("8320", 125, 1, False),  # purchases / cost of materials
        ("8518", 125, 1, True),  # cost of sales
        ("8519", 125, -1, True),  # gross profit is income
        ("8523", 125, 1, False),  # meals and entertainment
        ("9367", 125, 1, True),
        ("9369", 125, -1, True),  # net non-farming income
        ("9990", 125, 1, False),  # current income taxes
        ("9999", 125, -1, True),  # net income after taxes
    ],
)
def test_schedule_sign_and_total_flag(code: str, schedule: int, sign: int, total: bool) -> None:
    row = GifiCode.objects.get(code=code)
    assert (row.schedule, row.sign, row.is_summary) == (schedule, sign, total)


def test_fill_is_idempotent_and_repairs_rows() -> None:
    assert gifi.fill_attributes(apps) == 0
    GifiCode.objects.filter(code__in=("1001", "8000")).update(schedule=0, sign=1)
    assert gifi.fill_attributes(apps) == 2
    assert GifiCode.objects.get(code="8000").sign == -1
    assert GifiCode.objects.get(code="1001").schedule == 100


def test_seed_after_a_flush_sets_schedule_and_sign() -> None:
    GifiCode.objects.filter(code__startswith="9").delete()
    assert gifi.seed_gifi(apps) > 0
    assert GifiCode.objects.get(code="9999").schedule == 125
    assert GifiCode.objects.get(code="9999").sign == -1
    assert not GifiCode.objects.filter(schedule=0).exists()
