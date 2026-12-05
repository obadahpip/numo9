"""N-07-T03 — ``RemittanceRule``: the CRA remitting periods and due dates per remitter type,
seeded as platform data.

Acceptance: seeds. Also: the four types' segments and due-date rules, every seeded rule
unconfirmed with its source, the seed idempotent and never overwriting a platform edit,
``rule_set`` (ordered, the latest version in force, a gap refused), validation codes and the
database checks.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.remittances.models import (
    DueKind,
    RemittanceRule,
    RemittanceRuleError,
    RemitterType,
    rule_set,
)
from numo9.remittances.seed import load_seed, seed_rules

pytestmark = pytest.mark.django_db

DAY = dt.date(2026, 12, 6)


@pytest.fixture(autouse=True)
def seeded() -> None:
    seed_rules()  # idempotent: the data migration ran it; a flushed test database gets it back


def shape(remitter_type: str) -> list[tuple[Any, ...]]:
    return [
        (
            r.sequence,
            r.months,
            r.start_day,
            r.end_day,
            r.due_kind,
            r.due_months_after,
            r.due_day,
            r.due_working_days,
        )
        for r in rule_set(remitter_type, DAY)
    ]


def test_seeded_rules() -> None:
    assert RemittanceRule.objects.count() == 8
    assert not RemittanceRule.objects.filter(client_confirmed=True).exists()
    assert set(RemittanceRule.objects.values_list("source", flat=True)) == {load_seed()["source"]}
    assert set(RemittanceRule.objects.values_list("effective_from", flat=True)) == {
        dt.date(2020, 1, 1)
    }
    dom, wd = DueKind.DAY_OF_MONTH, DueKind.WORKING_DAYS_AFTER
    assert shape(RemitterType.REGULAR) == [(1, 1, 1, None, dom, 1, 15, None)]
    assert shape(RemitterType.QUARTERLY) == [(1, 3, 1, None, dom, 1, 15, None)]
    assert shape(RemitterType.ACCELERATED_1) == [
        (1, 1, 1, 15, dom, 0, 25, None),
        (2, 1, 16, None, dom, 1, 10, None),
    ]
    assert shape(RemitterType.ACCELERATED_2) == [
        (1, 1, 1, 7, wd, None, None, 3),
        (2, 1, 8, 14, wd, None, None, 3),
        (3, 1, 15, 21, wd, None, None, 3),
        (4, 1, 22, None, wd, None, None, 3),
    ]


def test_seed_is_idempotent_and_keeps_platform_edits() -> None:
    rule = RemittanceRule.objects.get(remitter_type="regular")
    rule.note = "Confirmed by Profitex"
    rule.client_confirmed = True
    rule.save()
    assert seed_rules() == 0
    rule.refresh_from_db()
    assert rule.note == "Confirmed by Profitex" and rule.client_confirmed


def test_rule_set_uses_the_latest_version_and_refuses_a_gap() -> None:
    # A new version from 2027: monthly due on the 20th (illustration only).
    RemittanceRule.objects.create(
        remitter_type="regular",
        sequence=1,
        start_day=1,
        due_kind="day_of_month",
        due_months_after=1,
        due_day=20,
        effective_from=dt.date(2027, 1, 1),
        source="test",
    )
    assert rule_set("regular", dt.date(2026, 12, 31))[0].due_day == 15
    assert rule_set("regular", dt.date(2027, 1, 1))[0].due_day == 20
    RemittanceRule.objects.filter(remitter_type="accelerated_2", sequence=2).delete()
    with pytest.raises(RemittanceRuleError) as refused:
        rule_set("accelerated_2", DAY)
    assert refused.value.code == "remittances.rule.set"
    with pytest.raises(RemittanceRuleError):
        rule_set("regular", dt.date(2019, 6, 1))  # nothing in force before 2020


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"remitter_type": "weekly"}, "remittances.rule.type"),
        ({"months": 2}, "remittances.rule.months"),
        ({"months": 3, "end_day": 15}, "remittances.rule.months"),
        ({"start_day": 29}, "remittances.rule.days"),
        ({"start_day": 10, "end_day": 5}, "remittances.rule.days"),
        ({"due_day": None}, "remittances.rule.due"),
        ({"due_kind": "working_days_after"}, "remittances.rule.due"),
        ({"due_kind": "whenever"}, "remittances.rule.due"),
    ],
)
def test_validation_codes(fields: dict[str, Any], code: str) -> None:
    values: dict[str, Any] = {
        "remitter_type": "regular",
        "sequence": 9,
        "start_day": 1,
        "due_kind": "day_of_month",
        "due_months_after": 1,
        "due_day": 15,
        "effective_from": dt.date(2030, 1, 1),
        "source": "test",
        **fields,
    }
    with pytest.raises(RemittanceRuleError) as refused:
        RemittanceRule(**values).save()
    assert {e.code for errors in refused.value.error_dict.values() for e in errors} == {code}


def test_database_checks() -> None:
    base: dict[str, Any] = {
        "remitter_type": "regular",
        "sequence": 9,
        "start_day": 1,
        "due_kind": "day_of_month",
        "due_months_after": 1,
        "due_day": 15,
        "effective_from": dt.date(2030, 1, 1),
        "source": "test",
    }
    for bad in (
        {"remitter_type": "weekly"},
        {"due_kind": "whenever"},
        {"months": 2},
        {"start_day": 0},
        {"end_day": 30},
        {"months": 3, "end_day": 15},
        {"due_working_days": 3},
        {"effective_to": dt.date(2029, 1, 1)},
        {"sequence": 1, "effective_from": dt.date(2020, 1, 1)},  # unique segment
    ):
        with pytest.raises(IntegrityError), transaction.atomic():
            RemittanceRule.objects.bulk_create([RemittanceRule(**{**base, **bad})])
