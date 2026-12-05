"""G-08-T02 — CorporateTaxRate: rates are effective-dated rows seeded from the published 2026
values (client to confirm); a rate changing inside the year is pro-rated by days."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from fractions import Fraction

import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction

from numo9.corptax.models import PROVINCES, CorporateTaxRate, CorptaxError
from numo9.corptax.rates import (
    RateMissing,
    check_overlap,
    format_percent,
    load_rate_seed,
    period_rate,
    rules,
    seed_corporate_tax_rates,
    to_money,
)

pytestmark = pytest.mark.django_db
D = Decimal
JAN1, DEC31 = dt.date(2026, 1, 1), dt.date(2026, 12, 31)


def test_seed_loads_every_row_and_is_idempotent() -> None:
    assert CorporateTaxRate.objects.count() == len(load_rate_seed()["rates"]) == 30
    assert seed_corporate_tax_rates() == 0
    call_command("seed_corporate_tax_rates", stdout=open("/dev/null", "w"))  # noqa: SIM115
    assert CorporateTaxRate.objects.count() == 30


def test_every_province_has_a_small_and_general_rate_for_2026() -> None:
    for code in PROVINCES:
        small = period_rate(code, "small_business", JAN1, DEC31)
        general = period_rate(code, "general", JAN1, DEC31)
        assert small.business_limit is not None and small.business_limit >= 500_000
        assert general.business_limit is None
        assert general.percent > small.percent


def test_federal_rates_are_net_and_older_years_covered() -> None:
    small = period_rate("CA", "small_business", JAN1, DEC31)
    assert (small.percent, small.business_limit) == (Fraction(9), Fraction(500_000))
    assert period_rate("CA", "general", dt.date(2020, 1, 1), dt.date(2020, 12, 31)).percent == 15


def test_seed_rows_say_client_to_confirm_and_name_their_source() -> None:
    assert "client to confirm" in load_rate_seed()["status"]
    for row in CorporateTaxRate.objects.all():
        assert row.source and row.client_confirmed is False
    nl = CorporateTaxRate.objects.get(jurisdiction="NL", rate_type="small_business")
    assert "UNSURE" in nl.note  # sources disagree: said, not invented


def test_ontario_rate_change_is_pro_rated_by_days() -> None:
    rows = CorporateTaxRate.objects.filter(jurisdiction="ON", rate_type="small_business")
    assert [r.rate for r in rows] == [D("3.2000"), D("2.2000")]  # two rows, not code
    on = period_rate("ON", "small_business", JAN1, DEC31)
    assert on.percent == (Fraction("3.2") * 181 + Fraction("2.2") * 184) / 365
    assert [s.days for s in on.segments] == [181, 184] and on.changes_in_period
    assert format_percent(on.percent) == "2.6959"
    assert to_money(Fraction(170_000) * on.percent / 100) == D("4583.01")
    after = period_rate("ON", "small_business", dt.date(2026, 7, 1), DEC31)
    assert after.percent == Fraction("2.2") and not after.changes_in_period


def test_a_day_without_a_rate_is_refused() -> None:
    with pytest.raises(RateMissing) as error:
        period_rate("ON", "general", dt.date(2025, 4, 1), dt.date(2026, 3, 31))
    assert error.value.day == dt.date(2025, 4, 1)
    assert error.value.code == "tax.corporate.rate_missing"
    assert "Ontario" in error.value.message


def test_database_rules() -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        CorporateTaxRate.objects.create(
            jurisdiction="ON",
            rate_type="general",
            rate=D("11.5"),
            business_limit=D("1"),
            effective_from=dt.date(2030, 1, 1),
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        CorporateTaxRate.objects.create(
            jurisdiction="ZZ", rate_type="general", rate=D("1"), effective_from=JAN1
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        CorporateTaxRate.objects.create(
            jurisdiction="ON",
            rate_type="general",
            rate=D("101"),
            effective_from=dt.date(2031, 1, 1),
        )


def test_overlap_is_refused_and_a_new_year_row_is_accepted() -> None:
    clash = CorporateTaxRate(
        jurisdiction="AB", rate_type="general", rate=D("7"), effective_from=dt.date(2027, 1, 1)
    )
    with pytest.raises(CorptaxError) as error:
        check_overlap(clash)
    assert error.value.error_dict["effective_from"][0].code == "tax.corporate.rate_overlap"
    open_row = CorporateTaxRate.objects.get(jurisdiction="AB", rate_type="general")
    open_row.effective_to = dt.date(2026, 12, 31)
    open_row.save()
    check_overlap(clash)
    clash.save()
    assert period_rate("AB", "general", JAN1, DEC31).percent == 8  # 2026 unchanged


def test_rules_are_data() -> None:
    data = rules()
    assert data["non_capital_loss"]["carry_forward_years"] == 20
    assert D(data["instalments"]["threshold"]) == D("3000.00")
    assert data["balance_due"]["ccpc_sbd_months_after_year_end"] == 3
