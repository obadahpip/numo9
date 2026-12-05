"""N-13-T03 — ``StatPayRule``: statutory holiday pay rules (eligibility parameters, lookback
window, divisor, premium multiplier) as data, seeded for ON, BC, AB, QC, NS, MB, SK and federal.

Acceptance: seeds load. Also: every seeded rule cites its statute and is "client to confirm";
the key statutory figures per province are in the data; rule versions are effective-dated and
never overlap; validation codes and database checks; commission variants fall back to the
standard rule; the seed is idempotent and keeps platform edits.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.holidays.models import (
    DivisorMethod,
    EarningKind,
    HolidayError,
    LookbackBasis,
    StatPayRule,
    StatPayVariant,
    stat_pay_rule_for,
)
from numo9.holidays.seed import RULE_FIELDS, load_rules, seed_stat_pay_rules
from numo9.tenancy.checks import PLATFORM_MODELS

pytestmark = pytest.mark.django_db
D = dt.date
SEEDED = ("ON", "BC", "AB", "QC", "NS", "MB", "SK", "FED")
CANADA_DAY = D(2026, 7, 1)


def code(error: HolidayError) -> str:
    return str(next(iter(error.error_dict.values()))[0].code)


def rule(jurisdiction: str, variant: str = StatPayVariant.STANDARD) -> StatPayRule:
    found = stat_pay_rule_for(jurisdiction, CANADA_DAY, variant)
    assert found is not None
    return found


def fields(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "jurisdiction": "PE",
        "effective_from": D(2026, 1, 1),
        "lookback_basis": LookbackBasis.WEEKS_BEFORE_HOLIDAY,
        "lookback_length": 4,
        "included_earnings": ["regular"],
        "divisor_method": DivisorMethod.FIXED,
        "divisor": Decimal("20"),
        "source": "Employment Standards Act (PEI)",
    }
    values.update(overrides)
    return values


# ---- seed ----------------------------------------------------------------------------------------


def test_seeds_load_for_the_eight_jurisdictions() -> None:
    assert set(StatPayRule.objects.values_list("jurisdiction", flat=True)) == set(SEEDED)
    assert StatPayRule.objects.count() == len(load_rules()["rules"]) == 10
    assert set(
        StatPayRule.objects.filter(variant=StatPayVariant.COMMISSION).values_list(
            "jurisdiction", flat=True
        )
    ) == {"QC", "FED"}
    assert not StatPayRule.objects.filter(client_confirmed=True).exists()
    for r in StatPayRule.objects.all():
        assert r.source and "Confidence" in r.note and "Client to confirm" in r.note, r
        assert r.effective_from == D(2026, 1, 1) and r.effective_to is None
        assert set(r.included_earnings) <= set(EarningKind.values)
        assert EarningKind.OVERTIME not in r.included_earnings  # overtime excluded everywhere
    assert "holidays.StatPayRule" in PLATFORM_MODELS


def test_seed_rows_carry_every_parameter() -> None:
    for row in load_rules()["rules"]:
        assert set(RULE_FIELDS) <= set(row), row["jurisdiction"]


def test_ontario_rule_data() -> None:
    on = rule("ON")
    assert on.requires_adjacent_days and on.forfeit_on_no_show
    assert on.min_days_employed == 0 and on.qualifying_days is None
    assert (on.lookback_basis, on.lookback_length) == (LookbackBasis.WEEKS_BEFORE_HOLIDAY_WEEK, 4)
    assert on.included_earnings == ["regular", "vacation_pay"]
    assert (on.divisor_method, on.divisor) == (DivisorMethod.FIXED, Decimal("20.00"))
    assert on.premium_multiplier == Decimal("1.50") and on.substitute_day_allowed


def test_provincial_rule_data() -> None:
    bc = rule("BC")
    assert (bc.min_days_employed, bc.qualifying_days, bc.qualifying_window_days) == (30, 15, 30)
    assert bc.divisor_method == DivisorMethod.DAYS_WORKED and bc.divisor is None
    assert (bc.lookback_basis, bc.lookback_length) == (LookbackBasis.DAYS_BEFORE_HOLIDAY, 30)
    assert (bc.premium_hours_cap, bc.premium_multiplier_after_cap) == (
        Decimal("12.00"),
        Decimal("2.00"),
    )
    assert bc.ineligible_multiplier == Decimal("1.00") and not bc.substitute_day_allowed
    ab = rule("AB")
    assert (ab.regular_day_weeks, ab.regular_day_window_weeks) == (5, 9)
    assert (ab.qualifying_days, ab.qualifying_window_days) == (30, 365)
    assert ab.divisor_method == DivisorMethod.DAYS_WORKED
    qc = rule("QC")
    assert qc.premium_multiplier == Decimal("1.00") and qc.substitute_day_allowed
    assert qc.lookback_basis == LookbackBasis.WEEKS_BEFORE_HOLIDAY_WEEK and qc.divisor == 20
    ns = rule("NS")
    assert ns.qualifying_counts_paid_days_off and ns.requires_adjacent_days
    assert ns.divisor_method == DivisorMethod.DAYS_WORKED
    sk = rule("SK")
    assert not sk.requires_adjacent_days and not sk.forfeit_on_no_show
    assert sk.lookback_basis == LookbackBasis.WEEKS_BEFORE_HOLIDAY and sk.divisor == 20
    mb = rule("MB")
    assert mb.requires_adjacent_days and mb.divisor == 20
    fed = rule("FED")
    assert not fed.requires_adjacent_days and fed.min_days_employed == 0
    assert fed.lookback_basis == LookbackBasis.WEEKS_BEFORE_HOLIDAY_WEEK and fed.divisor == 20


def test_commission_variants_and_fallback() -> None:
    fed = rule("FED", StatPayVariant.COMMISSION)
    assert (fed.variant, fed.lookback_length, fed.divisor) == ("commission", 12, Decimal("60"))
    qc = rule("QC", StatPayVariant.COMMISSION)
    assert (qc.variant, qc.lookback_length, qc.divisor) == ("commission", 12, Decimal("60"))
    # Federal commission formula needs 12 weeks of continuous employment: standard before that.
    hired = CANADA_DAY - dt.timedelta(days=30)
    short = stat_pay_rule_for("FED", CANADA_DAY, StatPayVariant.COMMISSION, hire_date=hired)
    assert short is not None and short.variant == StatPayVariant.STANDARD
    long = stat_pay_rule_for(
        "FED", CANADA_DAY, StatPayVariant.COMMISSION, hire_date=CANADA_DAY - dt.timedelta(days=84)
    )
    assert long is not None and long.variant == StatPayVariant.COMMISSION
    # No commission formula in Ontario: the standard rule.
    assert rule("ON", StatPayVariant.COMMISSION).variant == StatPayVariant.STANDARD


def test_no_rule_for_an_unseeded_jurisdiction_or_before_the_seed() -> None:
    assert stat_pay_rule_for("PE", CANADA_DAY) is None
    assert stat_pay_rule_for("ON", D(2025, 12, 25)) is None


def test_seed_is_idempotent_and_keeps_platform_edits() -> None:
    on = rule("ON")
    on.divisor = Decimal("21")
    on.save()
    assert seed_stat_pay_rules() == 0
    assert rule("ON").divisor == Decimal("21.00")
    on.delete()
    assert seed_stat_pay_rules() == 1
    assert rule("ON").divisor == Decimal("20.00")


# ---- versions --------------------------------------------------------------------------------


def test_effective_dated_versions() -> None:
    on = rule("ON")
    on.effective_to = D(2026, 12, 31)
    on.save()
    later = StatPayRule.objects.create(
        **{f: getattr(on, f) for f in RULE_FIELDS},
        jurisdiction="ON",
        effective_from=D(2027, 1, 1),
        source=on.source,
    )
    later.premium_multiplier = Decimal("2.00")
    later.save()
    assert rule("ON").pk == on.pk
    found = stat_pay_rule_for("ON", D(2027, 1, 1))
    assert found is not None and found.pk == later.pk


def test_versions_never_overlap() -> None:
    on = rule("ON")
    with transaction.atomic(), pytest.raises(IntegrityError):
        StatPayRule.objects.create(
            **{f: getattr(on, f) for f in RULE_FIELDS},
            jurisdiction="ON",
            effective_from=D(2026, 6, 1),
            source="overlap",
        )


def test_confirm_records_the_client_confirmation() -> None:
    on = rule("ON")
    on.confirm(D(2026, 12, 6))
    on.refresh_from_db()
    assert on.client_confirmed and on.confirmed_on == D(2026, 12, 6)


# ---- validation ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"jurisdiction": "XX"}, "holidays.jurisdiction"),
        ({"effective_to": D(2025, 12, 31)}, "holidays.statpay.dates"),
        ({"included_earnings": []}, "holidays.statpay.earnings"),
        ({"included_earnings": ["regular", "regular"]}, "holidays.statpay.earnings"),
        ({"included_earnings": ["tips"]}, "holidays.statpay.earnings"),
        ({"divisor": None}, "holidays.statpay.divisor"),
        ({"divisor": Decimal("0")}, "holidays.statpay.divisor"),
        ({"divisor_method": "magic"}, "holidays.statpay.divisor"),
        ({"qualifying_days": 15}, "holidays.statpay.qualifying"),
        ({"qualifying_days": 31, "qualifying_window_days": 30}, "holidays.statpay.qualifying"),
        ({"regular_day_weeks": 5}, "holidays.statpay.regular_day"),
        ({"regular_day_weeks": 10, "regular_day_window_weeks": 9}, "holidays.statpay.regular_day"),
        ({"premium_multiplier": Decimal("0.5")}, "holidays.statpay.multiplier"),
        ({"premium_hours_cap": Decimal("12")}, "holidays.statpay.premium_cap"),
        ({"confirmed_on": D(2026, 1, 2)}, "holidays.confirmed_on"),
    ],
)
def test_validation_codes(overrides: dict[str, Any], expected: str) -> None:
    with pytest.raises(HolidayError) as error:
        StatPayRule.objects.create(**fields(**overrides))
    assert code(error.value) == expected


def test_days_worked_divisor_clears_the_fixed_divisor() -> None:
    created = StatPayRule.objects.create(
        **fields(divisor_method=DivisorMethod.DAYS_WORKED, divisor=Decimal("20"))
    )
    assert created.divisor is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"divisor": None},
        {"divisor_method": DivisorMethod.DAYS_WORKED},
        {"lookback_length": 0},
        {"qualifying_days": 5},
        {"regular_day_weeks": 5},
        {"premium_multiplier": Decimal("0.90")},
        {"premium_hours_cap": Decimal("12")},
        {"confirmed_on": D(2026, 1, 2)},
        {"lookback_basis": "months"},
    ],
)
def test_database_checks(overrides: dict[str, Any]) -> None:
    with transaction.atomic(), pytest.raises(IntegrityError):
        StatPayRule.objects.bulk_create([StatPayRule(**fields(**overrides))])
