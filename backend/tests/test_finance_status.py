"""FN-01-T10 — the loan's status machine with guards and audit.

Acceptance: illegal transitions are refused (draft → paid off, paid off → active…); activation
needs valid terms, linked accounts and dates; paid off needs nothing owed; refinanced and written
off need a reason; each change is audited (status diff and finance.loan.status_changed); terms are
locked once active; archive only when nothing is owed.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.audit.models import AuditEvent
from numo9.finance.models import Loan, LoanStatus
from numo9.finance.revolving import record_draw, record_repayment
from numo9.finance.status import (
    StatusRefused,
    activate,
    archive,
    mark_paid_off,
    mark_refinanced,
    restore,
    write_off,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.finance_helpers import car_loan, chart_org

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return chart_org()


def code_of(call: object, *args: object, **kwargs: object) -> str:
    with pytest.raises(StatusRefused) as caught:
        call(*args, **kwargs)  # type: ignore[operator]
    return str(caught.value.code)


def test_draft_to_active_is_audited(org: Organisation) -> None:
    loan = activate(car_loan(org))
    assert loan.status == LoanStatus.ACTIVE and loan.status_changed_at is not None
    with org_context(org):
        event = AuditEvent.objects.get(action="finance.loan.status_changed")
        diff = AuditEvent.objects.filter(
            action="finance.loan.updated", object_id=str(loan.public_id)
        ).last()
    assert event.meta == {"from": "draft", "to": "active", "reason": ""}
    assert diff is not None and diff.changes["status"] == ["draft", "active"]


@pytest.mark.parametrize("call", [mark_paid_off, mark_refinanced, write_off])
def test_a_draft_can_only_be_activated(org: Organisation, call: object) -> None:
    assert code_of(call, car_loan(org), reason="x") == "finance.loan.illegal_transition"


def test_closed_loans_stay_closed(org: Organisation) -> None:
    loan = write_off(activate(car_loan(org)), reason="Borrower bankrupt")
    assert loan.status == LoanStatus.WRITTEN_OFF and loan.status_reason == "Borrower bankrupt"
    assert code_of(activate, loan) == "finance.loan.illegal_transition"
    assert code_of(mark_refinanced, loan, reason="x") == "finance.loan.illegal_transition"
    with pytest.raises(StatusRefused) as caught:
        activate(loan)
    assert caught.value.messages == [
        "A written off loan can't become active. It is closed: record a new loan instead."
    ]


def test_activation_guards(org: Organisation) -> None:
    assert code_of(activate, car_loan(org, provision=False)) == "finance.loan.accounts_missing"
    assert code_of(activate, car_loan(org, disbursement_date=None)) == "finance.loan.dates_required"
    assert code_of(activate, car_loan(org, currency="USD")) == "finance.loan.foreign_currency"
    bad = car_loan(org)
    Loan._base_manager.filter(pk=bad.pk).update(nominal_annual_rate=Decimal("150"))
    bad.refresh_from_db()
    with pytest.raises(Exception) as caught:
        activate(bad)
    assert "above 100 %" in str(caught.value)


def test_paid_off_needs_nothing_owed_and_others_need_a_reason(org: Organisation) -> None:
    loc = car_loan(
        org,
        type="line_of_credit",
        is_revolving=True,
        payment_type="interest_only",
        term_months=None,
        first_payment_date=None,
        disbursement_date=None,
    )
    loc = activate(loc)
    record_draw(loc, Decimal("500"), dt.date(2026, 11, 3))
    assert code_of(mark_paid_off, loc) == "finance.loan.balance_outstanding"
    record_repayment(loc, Decimal("500"), dt.date(2026, 11, 30))
    assert mark_paid_off(loc).status == LoanStatus.PAID_OFF
    active = activate(car_loan(org))
    assert code_of(mark_refinanced, active, reason=" ") == "finance.loan.reason_required"
    assert code_of(write_off, active, reason="") == "finance.loan.reason_required"
    assert mark_refinanced(active, reason="Refinanced with TD").status == LoanStatus.REFINANCED


def test_terms_are_locked_once_active(org: Organisation) -> None:
    loan = car_loan(org)
    with org_context(org):
        loan.nominal_annual_rate = Decimal("7.49")  # fine while a draft
        loan.save()
    loan = activate(loan)
    with org_context(org), pytest.raises(StatusRefused) as caught:
        loan.nominal_annual_rate = Decimal("5.00")
        loan.save()
    assert caught.value.code == "finance.loan.terms_locked"
    loan.refresh_from_db()
    with org_context(org):
        loan.security_note = "2026 Ford Transit"  # not a term: still editable
        loan.save()


def test_archive_only_when_nothing_is_owed(org: Organisation) -> None:
    active = activate(car_loan(org))
    assert code_of(archive, active) == "finance.loan.archive_active"
    draft = car_loan(org)
    archived = archive(draft)
    assert archived.archived_at is not None
    assert restore(archived).archived_at is None
