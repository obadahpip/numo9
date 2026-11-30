"""FN-01-T03 — ``Loan``: the loan register's record (terms, ledger links, status).

Acceptance: the migration applies; a loan saves with the quick-form fields and the ADR-0010
defaults; the database refuses a principal of zero, a negative rate, a balloon at or above the
principal and a disbursement after the first payment; the table has forced row-level security;
the tenant sweep has a factory for the model; every save is audited.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.audit.models import AuditEvent
from numo9.contacts.models import Contact
from numo9.finance.models import (
    COMPOUNDING_PER_YEAR,
    PAYMENTS_PER_YEAR,
    TRANSITIONS,
    Compounding,
    Loan,
    LoanDirection,
    LoanStatus,
    LoanType,
    PaymentFrequency,
    PaymentType,
    RateChangeBasis,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.tenancy.sweep import SWEEP_FACTORIES
from tests.item_helpers import ordinary_role, raw_count, rls_flags

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def make_loan(org: Organisation, **fields: Any) -> Loan:
    values: dict[str, Any] = {
        "type": LoanType.VEHICLE,
        "principal": Decimal("35000.00"),
        "nominal_annual_rate": Decimal("6.99"),
        "term_months": 60,
        "first_payment_date": dt.date(2026, 12, 1),
        **fields,
    }
    with org_context(org):
        loan = Loan(organisation=org, **values)
        loan.save()
        return loan


def test_a_car_loan_saves_with_the_adr_defaults(org: Organisation) -> None:
    with org_context(org):
        rbc = Contact(organisation=org, display_name="RBC Royal Bank", roles=["supplier"])
        rbc.save()
    loan = make_loan(org, contact=rbc, reference="VL-2026-0418")
    loan.refresh_from_db()
    assert loan.status == LoanStatus.DRAFT
    assert loan.direction == LoanDirection.BORROWED
    assert loan.compounding == Compounding.MONTHLY
    assert loan.payment_frequency == PaymentFrequency.MONTHLY
    assert loan.payment_type == PaymentType.BLENDED
    assert loan.rate_change_basis == RateChangeBasis.NEXT_PERIOD
    assert loan.currency == "CAD"
    assert loan.nominal_annual_rate == Decimal("6.9900")
    assert loan.annual_rate_fraction == Decimal("0.0699")  # what the FN-02 engine takes
    assert loan.label == "Vehicle loan — RBC Royal Bank"
    assert loan.number_of_payments == 60
    assert loan.is_borrowed and loan.is_draft and not loan.is_shareholder_loan


def test_number_of_payments_follows_frequency_and_amortisation(org: Organisation) -> None:
    weekly = make_loan(org, payment_frequency=PaymentFrequency.WEEKLY, term_months=60)
    assert weekly.number_of_payments == 260
    odd = make_loan(org, payment_frequency=PaymentFrequency.WEEKLY, term_months=1)
    assert odd.number_of_payments is None  # 4.33 payments: refused by FN-01-T05
    mortgage = make_loan(
        org, type=LoanType.MORTGAGE, term_months=60, amortisation_months=300, name="Mortgage"
    )
    assert mortgage.number_of_payments == 300 and mortgage.label == "Mortgage"
    assert make_loan(org, type=LoanType.SHAREHOLDER, term_months=None).number_of_payments is None


def test_frequency_tables_match_adr_0009() -> None:
    assert COMPOUNDING_PER_YEAR == {
        "monthly": 12,
        "semi_annual": 2,
        "annual": 1,
        "daily": 365,
        "simple": None,
    }
    assert PAYMENTS_PER_YEAR == {
        "weekly": 52,
        "bi_weekly": 26,
        "semi_monthly": 24,
        "monthly": 12,
        "quarterly": 4,
        "annual": 1,
    }
    assert TRANSITIONS[LoanStatus.DRAFT] == {LoanStatus.ACTIVE}
    assert TRANSITIONS[LoanStatus.ACTIVE] == {
        LoanStatus.PAID_OFF,
        LoanStatus.REFINANCED,
        LoanStatus.WRITTEN_OFF,
    }


@pytest.mark.parametrize(
    ("fields", "constraint"),
    [
        ({"principal": Decimal("0.00")}, "finance_loan_principal_positive"),
        ({"nominal_annual_rate": Decimal("-1")}, "finance_loan_rate_not_negative"),
        ({"balloon_amount": Decimal("35000.00")}, "finance_loan_balloon_below_principal"),
        ({"term_months": 0}, "finance_loan_term_positive"),
        (
            {"disbursement_date": dt.date(2026, 12, 2)},
            "finance_loan_disbursed_before_first_payment",
        ),
        ({"status": "closed"}, "finance_loan_status_valid"),
    ],
)
def test_the_database_refuses_impossible_terms(
    org: Organisation, fields: dict[str, Any], constraint: str
) -> None:
    with pytest.raises(IntegrityError, match=constraint), transaction.atomic():
        make_loan(org, **fields)


def test_the_table_has_forced_row_level_security(org: Organisation) -> None:
    assert rls_flags("finance_loan") == (True, True)
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    make_loan(org)
    make_loan(other)
    make_loan(other)
    with org_context(org), ordinary_role():
        assert raw_count("finance_loan") == 1
    with org_context(other), ordinary_role():
        assert raw_count("finance_loan") == 2


def test_the_tenant_sweep_has_a_loan_factory(org: Organisation) -> None:
    assert "finance.Loan" in SWEEP_FACTORIES
    row = SWEEP_FACTORIES["finance.Loan"](org)
    assert isinstance(row, Loan) and row.organisation_id == org.pk


def test_every_save_is_audited(org: Organisation) -> None:
    loan = make_loan(org)
    with org_context(org):
        loan.nominal_annual_rate = Decimal("7.25")
        loan.save()
        events = list(
            AuditEvent.objects.filter(object_id=str(loan.public_id))
            .order_by("id")
            .values_list("action", "changes")
        )
    assert [a for a, _ in events] == ["finance.loan.created", "finance.loan.updated"]
    old, new = events[1][1]["nominal_annual_rate"]
    assert (Decimal(old), Decimal(new)) == (Decimal("6.99"), Decimal("7.25"))
