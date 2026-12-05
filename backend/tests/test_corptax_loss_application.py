"""G-08-T06 — step 4: non-capital loss application, oldest first, capped at the losses available
and net income for tax; the 20-year expiry is data."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from numo9.corptax.losses import losses_for
from numo9.corptax.steps import AvailableLoss, LossTooMuch, available_losses, loss_steps
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

D = Decimal
money = st.decimals(min_value=0, max_value=10_000_000, places=2, allow_nan=False)


def loss(year: int, amount: str) -> AvailableLoss:
    return AvailableLoss(year, D(amount), year + 20)


def test_oldest_first_and_default_maximum() -> None:
    steps = loss_steps(D("10000.00"), (loss(2024, "3000.00"), loss(2022, "8500.00")))
    assert steps.maximum == steps.applied == D("10000.00")
    assert steps.allocation == ((2022, D("8500.00")), (2024, D("1500.00")))
    assert steps.taxable_income == D("0.00")
    chosen = loss_steps(D("10000.00"), (loss(2022, "8500.00"),), D("2000.00"))
    assert chosen.allocation == ((2022, D("2000.00")),) and chosen.taxable_income == D("8000.00")


def test_cannot_apply_more_than_available_or_income() -> None:
    with pytest.raises(LossTooMuch) as error:
        loss_steps(D("5000.00"), (loss(2022, "8500.00"),), D("5000.01"))
    assert error.value.maximum == D("5000.00") and error.value.code == "tax.corporate.loss_too_much"
    assert "5000.00" in error.value.message
    with pytest.raises(LossTooMuch):
        loss_steps(D("9000.00"), (loss(2022, "8500.00"),), D("8500.01"))
    with pytest.raises(LossTooMuch):
        loss_steps(D("9000.00"), (loss(2022, "8500.00"),), D("-1"))


def test_loss_year_applies_nothing_and_creates_a_loss() -> None:
    steps = loss_steps(D("-1300.00"), (loss(2022, "8500.00"),))
    assert (steps.applied, steps.loss_created, steps.taxable_income) == (
        D("0"),
        D("1300.00"),
        D("0.00"),
    )
    with pytest.raises(LossTooMuch):
        loss_steps(D("-1300.00"), (loss(2022, "8500.00"),), D("1.00"))


def test_expiry_rule_and_only_earlier_years() -> None:
    usable, expired = available_losses(
        [(2005, D("100")), (2006, D("200")), (2026, D("50")), (2010, D("0"))], 2026, 20
    )
    assert [x.loss_year for x in usable] == [2006]
    assert [x.loss_year for x in expired] == [2005]
    assert usable[0].last_year == 2026


@settings(max_examples=1000, deadline=None)
@given(
    income=st.decimals(min_value=-1_000_000, max_value=10_000_000, places=2, allow_nan=False),
    amounts=st.lists(money, max_size=6),
    share=st.fractions(min_value=0, max_value=1),
)
def test_property_never_more_than_available(income: D, amounts: list[D], share: Any) -> None:
    available = tuple(loss(2000 + i, f"{a:.2f}") for i, a in enumerate(amounts))
    total = sum((a.remaining for a in available), D(0))
    maximum = max(D(0), min(total, income))
    requested = (maximum * share.numerator / share.denominator).quantize(D("0.01"), "ROUND_DOWN")
    steps = loss_steps(income, available, requested)
    assert steps.applied == requested <= maximum
    assert steps.applied <= total and steps.applied <= max(income, D(0))
    assert sum((amount for _y, amount in steps.allocation), D(0)) == steps.applied
    remaining = {x.loss_year: x.remaining for x in available}
    assert all(amount <= remaining[year] for year, amount in steps.allocation)
    years = [year for year, _a in steps.allocation]
    assert years == sorted(years)  # oldest first
    # every loss before the last one used is used up
    for year, amount in steps.allocation[:-1]:
        assert amount == remaining[year]
    assert steps.taxable_income == max(D(0), income - steps.applied)


@pytest.mark.django_db
def test_reads_the_carry_forward_table_with_own_application_added_back() -> None:
    from numo9.assets.cca_models import LossCarryForward

    org = Organisation.objects.create(name="Loss Co.")
    with org_context(org):
        for year, created, applied in ((2003, "50", "0"), (2024, "8500", "1000"), (2027, "9", "0")):
            LossCarryForward(
                organisation=org, tax_year=year, amount_created=D(created), applied=D(applied)
            ).save()
    usable, expired = losses_for(org, 2026)
    assert [(x.loss_year, x.remaining) for x in usable] == [(2024, D("7500.00"))]
    assert [x.loss_year for x in expired] == [2003]
    usable, _expired = losses_for(org, 2026, own={2024: D("1000.00")})
    assert usable[0].remaining == D("8500.00")
