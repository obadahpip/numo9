"""N-03-T09 — automobile standby charge and operating expense benefit calculator, data-driven
(rates and kilometres from the edition's ``MiscConstant`` figures).

Acceptance (unit): the fixtures match the CRA examples (Employers' Guide T4130: the 30-day period
rounding — 20 days 0.67, 130 → 4, 135 → 4, 140 → 5; operating expense benefit 10,000 km × 0.34 −
800.00 = 2,600.00 and 12,000 km × 0.34 − 500.00 = 3,580.00). Also: the standby charge owned /
leased / salesperson, the reduced standby charge and both conditions, the 50 % election, full
reimbursement, per pay, the rates read from the edition in force (a missing figure is named),
input validation, and the pay-item formula in a pay run.
"""

from __future__ import annotations

import datetime as dt
import io
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import call_command

from numo9.payroll.automobile import (
    AutomobileError,
    AutomobileInputs,
    AutomobileRates,
    calculate,
    rates_for,
    thirty_day_periods,
)
from numo9.payroll.constants import clear_cache
from numo9.payroll.items import FORMULAS
from numo9.payroll.models import MiscConstant, PayrollEdition, PayRunItem
from numo9.payroll.population import create_regular_run
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_item_helpers import assign
from tests.payroll_run_helpers import PERIOD, employee, schedule

D = Decimal
#: The 2026 figures as the seeded edition carries them (for the pure-function tests).
RATES = AutomobileRates(
    "T4127 January 2026",
    {
        "auto_standby_rate": D("0.02"),
        "auto_standby_rate_sales": D("0.015"),
        "auto_lease_numerator": D("2"),
        "auto_lease_denominator": D("3"),
        "auto_period_days": D("30"),
        "auto_reduced_km_per_period": D("1667"),
        "auto_business_use_threshold": D("0.5"),
        "auto_operating_rate": D("0.34"),
        "auto_operating_rate_sales": D("0.31"),
        "auto_operating_election": D("0.5"),
    },
)


def inputs(**fields: Any) -> AutomobileInputs:
    return AutomobileInputs.from_dict(fields)


@pytest.mark.parametrize(
    ("days", "periods"), [(20, "0.67"), (130, "4"), (135, "4"), (140, "5"), (365, "12")]
)
def test_thirty_day_periods_cra_rounding(days: int, periods: str) -> None:
    assert thirty_day_periods(days, D("30")) == D(periods)


def test_cra_operating_benefit_examples() -> None:
    first = calculate(
        inputs(personal_km="10000", total_km="30000", reimbursed_operating="800"), RATES
    )
    assert (first.operating, first.operating_net, first.total) == (
        D("3400.00"),
        D("2600.00"),
        D("2600.00"),
    )
    second = calculate(
        inputs(personal_km="12000", total_km="36000", reimbursed_operating="500"), RATES
    )
    assert (second.operating, second.total) == (D("4080.00"), D("3580.00"))


def test_standby_charge_reduced_operating_and_per_pay() -> None:
    """The n03-493 wireframe: 36,000.00, 365 days, 10,000 of 30,000 km, bi-weekly."""
    result = calculate(
        inputs(
            cost="36,000.00",
            days_available=365,
            personal_km=10000,
            total_km=30000,
            periods_per_year=26,
        ),
        RATES,
    )
    assert (result.periods, result.standby) == (D("12"), D("8640.00"))
    assert result.reduced and result.standby_after_reduction == D("4319.14")
    assert result.operating == D("3400.00") and result.operating_method == "per_km"
    assert (result.total, result.per_pay) == (D("7719.14"), D("296.89"))
    assert result.business_use == D("0.6667") and result.edition == "T4127 January 2026"
    keys = [s["key"] for s in result.steps]
    assert keys == [
        "periods",
        "standby",
        "reduced",
        "standby_reimbursed",
        "operating",
        "operating_reimbursed",
        "total",
        "per_pay",
    ]
    assert result.steps[1]["working"] == "2 % × 36,000.00 × 12"
    assert result.as_dict()["total"] == "7719.14"


def test_no_reduction_unless_both_conditions() -> None:
    mostly_personal = calculate(
        inputs(cost="36000", days_available=365, personal_km=20000, total_km=30000), RATES
    )
    assert not mostly_personal.reduced and mostly_personal.standby_after_reduction == D("8640.00")
    too_far = calculate(
        inputs(cost="36000", days_available=365, personal_km=25000, total_km=60000), RATES
    )
    assert not too_far.reduced  # business use 58 % but 25,000 km > 20,004


def test_leased_salesperson_election_and_reimbursements() -> None:
    leased = calculate(
        inputs(ownership="leased", lease_cost="6000", days_available=365, personal_km="0"), RATES
    )
    assert leased.standby == D("4000.00")
    sales = calculate(
        inputs(cost="40000", days_available=365, personal_km=5000, total_km=10000, salesperson=1),
        RATES,
    )
    assert sales.standby == D("7200.00")  # 1.5 % × 40,000 × 12; business use exactly 50 %
    assert not sales.reduced and sales.operating == D("1550.00")  # 5,000 × 0.31
    elected = calculate(
        inputs(
            cost="36000",
            days_available=365,
            personal_km=10000,
            total_km=30000,
            elect_half=True,
            reimbursed_standby="319.14",
        ),
        RATES,
    )
    assert elected.operating_method == "election" and elected.operating == D("2159.57")
    assert elected.standby_net == D("4000.00") and elected.total == D("6159.57")
    repaid = calculate(
        inputs(personal_km=10000, total_km=30000, reimbursed_all_operating=True), RATES
    )
    assert repaid.operating == D("0") and repaid.operating_method == "reimbursed"


@pytest.mark.parametrize(
    "fields",
    [{"cost": "abc"}, {"personal_km": "-1"}, {"days_available": "12.5"}, {"ownership": "rented"}],
)
def test_bad_inputs_refused(fields: dict[str, Any]) -> None:
    with pytest.raises(AutomobileError) as caught:
        inputs(**fields)
    assert next(iter(caught.value.error_dict.values()))[0].code == "payroll.automobile.input"


@pytest.mark.django_db
def test_rates_from_the_edition_in_force_and_missing_named() -> None:
    clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())
    rates = rates_for(dt.date(2026, 12, 11))
    assert rates.edition == "T4127 July 2026"
    assert rates["auto_operating_rate"] == D("0.34") and rates["auto_reduced_km_per_period"] == 1667
    # Figures are frozen once active: reopen the edition as a draft to remove one.

    july = PayrollEdition.objects.get(name="T4127 July 2026")
    PayrollEdition.objects.filter(pk=july.pk).update(status="draft")
    MiscConstant.objects.filter(edition=july, code="auto_period_days").delete()
    PayrollEdition.objects.filter(pk=july.pk).update(status="active")
    with pytest.raises(AutomobileError) as caught:
        rates_for(dt.date(2026, 12, 11))
    assert caught.value.code == "payroll.automobile.rate_missing"
    assert caught.value.params == {"edition": "T4127 July 2026", "code": "auto_period_days"}


@pytest.mark.django_db
def test_pay_item_formula_in_a_pay_run() -> None:
    clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())
    assert "automobile" in FORMULAS
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    sched = schedule(org)
    maya = employee(org, sched, "Maya", "Chen")
    assign(
        org,
        maya,
        "automobile",
        inputs={"cost": "36000", "days_available": 365, "personal_km": 10000, "total_km": 30000},
    )
    pay_run = create_regular_run(sched, *PERIOD)
    with org_context(org):
        item = PayRunItem.objects.get(line__run=pay_run, code="automobile")
    assert (item.kind, item.amount) == ("benefit", D("296.89"))
