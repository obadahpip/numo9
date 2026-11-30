"""FN-01-T05 — loan validation service: invalid terms and combinations are refused with
plain-language messages (phase plan §3.5), every problem at once, each with a stable code.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError

from numo9.contacts.models import Contact
from numo9.finance.models import Loan, LoanFee, LoanRateChange, LoanType
from numo9.finance.validation import (
    LoanInvalid,
    errors_of,
    messages_of,
    term_multiple,
    validate_fee,
    validate_loan,
    validate_rate_change,
)
from numo9.ledger.models import Account
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def loan_of(org: Organisation, **fields: Any) -> Loan:
    values: dict[str, Any] = {
        "type": LoanType.VEHICLE,
        "principal": Decimal("35000.00"),
        "nominal_annual_rate": Decimal("6.99"),
        "term_months": 60,
        "disbursement_date": dt.date(2026, 11, 15),
        "first_payment_date": dt.date(2026, 12, 1),
        **fields,
    }
    return Loan(organisation=org, **values)


def refused(loan: Loan) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    with org_context(loan.organisation), pytest.raises(LoanInvalid) as caught:
        validate_loan(loan)
    return errors_of(caught.value), messages_of(caught.value)


def test_the_car_loan_is_valid(org: Organisation) -> None:
    loan = loan_of(org, currency="cad")
    with org_context(org):
        validate_loan(loan)
        loan.full_clean()
    assert loan.currency == "CAD"


def test_disbursement_after_first_payment_is_refused_with_both_dates(org: Organisation) -> None:
    codes, messages = refused(loan_of(org, first_payment_date=dt.date(2026, 11, 1)))
    assert codes == {"first_payment_date": ["finance.loan.first_payment_before_disbursement"]}
    assert messages["first_payment_date"] == [
        "The first payment (1 Nov 2026) is before the money was paid out (15 Nov 2026). Move "
        "the first payment to 15 Nov 2026 or later, or correct the disbursement date."
    ]


def test_balloon_at_or_above_the_amount_names_both(org: Organisation) -> None:
    codes, messages = refused(loan_of(org, balloon_amount=Decimal("40000")))
    assert codes == {"balloon_amount": ["finance.loan.balloon_too_high"]}
    assert messages["balloon_amount"] == [
        "The balloon (40,000.00) must be less than the amount (35,000.00). Lower the balloon or "
        "verify the amount."
    ]
    validate_loan(loan_of(org, balloon_amount=Decimal("34999.99")))


@pytest.mark.parametrize(
    ("fields", "field", "code"),
    [
        ({"principal": Decimal("0")}, "principal", "finance.loan.principal_required"),
        ({"principal": Decimal("-5")}, "principal", "finance.loan.principal_required"),
        (
            {"nominal_annual_rate": Decimal("-1")},
            "nominal_annual_rate",
            "finance.loan.rate_negative",
        ),
        (
            {"nominal_annual_rate": Decimal("150")},
            "nominal_annual_rate",
            "finance.loan.rate_too_high",
        ),
        ({"term_months": 0}, "term_months", "finance.loan.term_range"),
        ({"term_months": 601}, "term_months", "finance.loan.term_range"),
        ({"amortisation_months": 24}, "amortisation_months", "finance.loan.amortisation_short"),
        ({"balloon_amount": Decimal("-1")}, "balloon_amount", "finance.loan.balloon_negative"),
        ({"payment_type": "custom"}, "payment_amount", "finance.loan.payment_required"),
        ({"currency": "CA"}, "currency", "finance.loan.currency_invalid"),
        ({"term_months": None}, "term_months", "finance.loan.term_required"),
    ],
)
def test_ranges(org: Organisation, fields: dict[str, Any], field: str, code: str) -> None:
    codes, messages = refused(loan_of(org, **fields))
    assert codes == {field: [code]}
    assert all("invalid" not in m.lower() for m in messages[field])


def test_rate_boundaries_are_accepted(org: Organisation) -> None:
    validate_loan(loan_of(org, nominal_annual_rate=Decimal("0")))  # interest-free
    validate_loan(loan_of(org, nominal_annual_rate=Decimal("100")))
    validate_loan(loan_of(org, term_months=1))


@pytest.mark.parametrize(
    ("frequency", "months", "ok"),
    [
        ("weekly", 60, True),
        ("weekly", 1, False),
        ("weekly", 3, True),
        ("bi_weekly", 3, False),
        ("bi_weekly", 6, True),
        ("semi_monthly", 1, True),
        ("monthly", 7, True),
        ("quarterly", 4, False),
        ("annual", 18, False),
        ("annual", 24, True),
    ],
)
def test_term_must_make_whole_payments(
    org: Organisation, frequency: str, months: int, ok: bool
) -> None:
    loan = loan_of(org, payment_frequency=frequency, term_months=months)
    if ok:
        validate_loan(loan)
        return
    codes, messages = refused(loan)
    assert codes == {"term_months": ["finance.loan.term_not_whole"]}
    assert (
        f"multiple of {term_multiple(loan.payments_per_year)} months" in messages["term_months"][0]
    )


def test_weekly_message(org: Organisation) -> None:
    _codes, messages = refused(loan_of(org, payment_frequency="weekly", term_months=1))
    assert messages["term_months"] == [
        "Weekly payments over 1 months come to 4.33 payments, not a whole number. Choose a "
        "period that is a multiple of 3 months, or another payment frequency."
    ]


def test_amortisation_period_decides_the_payment_count(org: Organisation) -> None:
    codes, _ = refused(
        loan_of(org, payment_frequency="bi_weekly", term_months=60, amortisation_months=301)
    )
    assert codes == {"amortisation_months": ["finance.loan.term_not_whole"]}


def test_interest_only_has_no_separate_balloon(org: Organisation) -> None:
    codes, _ = refused(loan_of(org, payment_type="interest_only", balloon_amount=Decimal("10000")))
    assert codes == {"balloon_amount": ["finance.loan.balloon_interest_only"]}


def test_custom_payment_needs_no_term(org: Organisation) -> None:
    demand = loan_of(
        org,
        type=LoanType.SHAREHOLDER,
        term_months=None,
        payment_type="custom",
        payment_amount=Decimal("500"),
        nominal_annual_rate=Decimal("0"),
    )
    validate_loan(demand)


def test_every_problem_is_listed_at_once(org: Organisation) -> None:
    codes, _ = refused(
        loan_of(
            org,
            principal=Decimal("0"),
            nominal_annual_rate=Decimal("250"),
            first_payment_date=dt.date(2026, 11, 1),
        )
    )
    assert set(codes) == {"principal", "nominal_annual_rate", "first_payment_date"}


def account(org: Organisation, code: str, name: str, subtype: str, **fields: Any) -> Account:
    with org_context(org):
        row = Account(
            organisation=org, code=code, name_i18n={"en-ca": name}, subtype=subtype, **fields
        )
        row.save()
        return row


def test_accounts_must_fit_the_direction(org: Organisation) -> None:
    expense = account(org, "6950", "Loan interest", "operating_expense")
    liability = account(org, "2795", "Car loan", "non_current_liability")
    with org_context(org):
        validate_loan(loan_of(org, loan_account=liability, interest_account=expense))
    codes, messages = refused(loan_of(org, loan_account=expense, interest_account=liability))
    assert codes == {
        "loan_account": ["finance.loan.account_type"],
        "interest_account": ["finance.loan.account_type"],
    }
    assert messages["loan_account"] == [
        "6950 · Loan interest is of type Expense. The loan account of a borrowed loan is a "
        "liability account."
    ]
    codes, _ = refused(loan_of(org, direction="lent", loan_account=liability))
    assert codes == {"loan_account": ["finance.loan.account_type"]}
    codes, _ = refused(loan_of(org, bank_account=liability))
    assert codes == {"bank_account": ["finance.loan.bank_account"]}


def test_contact_of_another_organisation_is_refused(org: Organisation) -> None:
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    with org_context(other):
        stranger = Contact(organisation=other, display_name="Someone", roles=["supplier"])
        stranger.save()
    codes, _ = refused(loan_of(org, contact=stranger))
    assert codes == {"contact": ["finance.loan.contact_other_organisation"]}


def test_full_clean_runs_the_service(org: Organisation) -> None:
    with org_context(org), pytest.raises(ValidationError) as caught:
        loan_of(org, nominal_annual_rate=Decimal("150")).full_clean()
    assert errors_of(caught.value) == {"nominal_annual_rate": ["finance.loan.rate_too_high"]}


def test_rate_change_and_fee_rules(org: Organisation) -> None:
    loan = loan_of(org)
    with pytest.raises(LoanInvalid) as caught:
        validate_rate_change(
            LoanRateChange(
                organisation=org,
                loan=loan,
                effective_date=dt.date(2026, 10, 1),
                new_rate=Decimal("120"),
                reason=" ",
            )
        )
    assert errors_of(caught.value) == {
        "new_rate": ["finance.rate_change.rate_range"],
        "reason": ["finance.rate_change.reason_required"],
        "effective_date": ["finance.rate_change.before_start"],
    }
    with pytest.raises(LoanInvalid) as caught:
        validate_fee(LoanFee(organisation=org, loan=loan, description="", amount=Decimal("0")))
    assert errors_of(caught.value) == {
        "description": ["finance.fee.description_required"],
        "amount": ["finance.fee.amount_required"],
    }
