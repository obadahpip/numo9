"""FN-01-T04 — ``LoanRateChange`` and ``LoanFee``.

Acceptance: the migration applies; a rate change (loan, effective date, new rate, reason) and a
fee (amount, capitalise / expense, date) save and are audited; the database refuses a negative
rate, an empty reason, two changes on the same day, a fee of zero and an unknown treatment; both
tables have forced row-level security and sweep factories.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.audit.models import AuditEvent
from numo9.finance.models import FeeTreatment, Loan, LoanFee, LoanRateChange, RateType
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.tenancy.sweep import SWEEP_FACTORIES
from tests.item_helpers import rls_flags

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def loan(org: Organisation) -> Loan:
    with org_context(org):
        row = Loan(
            organisation=org,
            principal=Decimal("48000.00"),
            nominal_annual_rate=Decimal("8.25"),
            rate_type=RateType.VARIABLE,
            term_months=36,
            first_payment_date=dt.date(2026, 1, 15),
        )
        row.save()
        return row


def rate_change(loan: Loan, **fields: Any) -> LoanRateChange:
    values: dict[str, Any] = {
        "effective_date": dt.date(2027, 3, 1),
        "new_rate": Decimal("7.75"),
        "reason": "Prime down 0.50",
        **fields,
    }
    with org_context(loan.organisation):
        row = LoanRateChange(organisation=loan.organisation, loan=loan, **values)
        row.save()
        return row


def fee(loan: Loan, **fields: Any) -> LoanFee:
    values: dict[str, Any] = {
        "description": "Documentation fee",
        "amount": Decimal("250.00"),
        "treatment": FeeTreatment.CAPITALISE,
        "date": dt.date(2025, 12, 15),
        **fields,
    }
    with org_context(loan.organisation):
        row = LoanFee(organisation=loan.organisation, loan=loan, **values)
        row.save()
        return row


def test_rate_changes_and_fees_save_and_are_audited(loan: Loan) -> None:
    change = rate_change(loan)
    rate_change(loan, effective_date=dt.date(2027, 9, 1), new_rate=Decimal("7.5"))
    capitalised = fee(loan)
    fee(loan, description="Registration (PPSA)", amount=Decimal("68.00"), treatment="expense")
    with org_context(loan.organisation):
        assert [c.new_rate for c in loan.rate_changes.all()] == [
            Decimal("7.7500"),
            Decimal("7.5000"),
        ]
        assert [f.treatment for f in loan.fees.all()] == ["capitalise", "expense"]
        actions = set(
            AuditEvent.objects.filter(
                object_id__in=[str(change.public_id), str(capitalised.public_id)]
            ).values_list("action", flat=True)
        )
    assert actions == {"finance.loanratechange.created", "finance.loanfee.created"}
    assert str(change).endswith("7.75 % from 2027-03-01")


@pytest.mark.parametrize(
    ("fields", "constraint"),
    [
        ({"new_rate": Decimal("-0.5")}, "finance_rate_change_not_negative"),
        ({"reason": ""}, "finance_rate_change_reason"),
    ],
)
def test_the_database_refuses_bad_rate_changes(
    loan: Loan, fields: dict[str, Any], constraint: str
) -> None:
    with pytest.raises(IntegrityError, match=constraint), transaction.atomic():
        rate_change(loan, **fields)


def test_one_rate_change_per_loan_and_day(loan: Loan) -> None:
    rate_change(loan)
    with (
        pytest.raises(IntegrityError, match="finance_rate_change_one_per_day"),
        transaction.atomic(),
    ):
        rate_change(loan, new_rate=Decimal("7.00"))


@pytest.mark.parametrize(
    ("fields", "constraint"),
    [
        ({"amount": Decimal("0.00")}, "finance_fee_amount_positive"),
        ({"treatment": "waive"}, "finance_fee_treatment_valid"),
        ({"description": ""}, "finance_fee_description"),
    ],
)
def test_the_database_refuses_bad_fees(loan: Loan, fields: dict[str, Any], constraint: str) -> None:
    with pytest.raises(IntegrityError, match=constraint), transaction.atomic():
        fee(loan, **fields)


def test_isolation_and_sweep(org: Organisation) -> None:
    assert rls_flags("finance_loanratechange") == (True, True)
    assert rls_flags("finance_loanfee") == (True, True)
    for label, model in (("finance.LoanRateChange", LoanRateChange), ("finance.LoanFee", LoanFee)):
        row = SWEEP_FACTORIES[label](org)
        assert isinstance(row, model) and row.organisation_id == org.pk
