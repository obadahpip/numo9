"""FN-03-T07 — bank-match matcher: bank lines that look like a loan's scheduled payment.

Acceptance: a statement line imported through F-02 ("RBC ROYAL BANK LOAN PMT 0418", −692.88, the
day after the due date) is suggested as payment #14 of 60 of the car loan, with the amount, date,
payee and reference evidence and the split preview (Dr loan 527.36, Dr interest 165.52, Cr bank
692.88); a spend-money transaction is suggested the same way; an amount within the tolerance (50.00
extra) is suggested with its difference; outside the tolerance or the date window, the wrong
direction, a posted payment and a line already used are never suggested; the loan's own list of
open bank lines finds it too.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.banking.models import StatementLine
from numo9.banking.transactions import MoneyLine, MoneySpec, record_bank_transaction
from numo9.finance.bank_match import (
    from_bank_transaction,
    from_statement_line,
    loan_suggestions,
    suggest,
)
from numo9.finance.models import Loan, LoanPosting
from numo9.finance.posting import post_payment
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.finance_helpers import account, chart_org
from tests.loan_posting_helpers import active_car_loan, chequing, import_lines

pytestmark = pytest.mark.django_db
D = dt.date


@pytest.fixture
def org() -> Organisation:
    return chart_org()


def loan_with_13_posted(org: Organisation) -> Loan:
    loan = active_car_loan(org)
    for n in range(1, 14):
        post_payment(loan, n)
    return loan


def test_imported_payment_is_matched_to_line_14(org: Organisation) -> None:
    loan = loan_with_13_posted(org)
    bank = chequing(org)
    hydro, payment, deposit = import_lines(
        org,
        bank,
        [
            ("2028-01-02", "HYDRO ONE", "-214.10"),
            ("2028-01-02", "RBC ROYAL BANK LOAN PMT 0418", "-692.88"),
            ("2028-01-03", "E-TRANSFER DEPOSIT", "2260.00"),
        ],
    )
    (found,) = suggest(from_statement_line(payment))
    assert found.loan == loan and found.line.n == 14 and found.count == 60
    assert found.days == 1 and found.difference == Decimal("0.00")
    assert found.reasons["amount"] == 40 and found.reasons["reference"] == 15
    assert found.reasons["contact"] > 0 and found.reasons["date"] > 20
    assert found.score >= 90
    body = found.as_dict()
    assert body["payment"] == {
        "n": 14,
        "count": 60,
        "date": "2028-01-01",
        "payment": "692.88",
        "interest": "165.52",
        "principal": "527.36",
        "closing": "27888.58",
        "status": "scheduled",
        "late_fee": "0.00",
    }
    assert [(r["account"]["code"], r["debit"], r["credit"]) for r in body["preview"]] == [
        (loan.loan_account.code, "527.36", "0.00"),
        (loan.interest_account.code, "165.52", "0.00"),
        ("1010", "0.00", "692.88"),
    ]
    assert suggest(from_statement_line(hydro)) == []
    assert suggest(from_statement_line(deposit)) == []  # money in: not a borrowed loan's payment


def test_a_spend_money_transaction_is_suggested(org: Organisation) -> None:
    loan = active_car_loan(org)
    bank = chequing(org)
    with org_context(org):
        spend = record_bank_transaction(
            MoneySpec(
                "spend",
                bank,
                D(2026, 12, 1),
                [MoneyLine(account(org, "6050"), Decimal("692.88"), description="Car loan")],
                contact=loan.contact,
                tax_mode="no_tax",
            )
        )
    (found,) = suggest(from_bank_transaction(spend))
    assert found.line.n == 1 and found.reasons["amount"] == 40 and found.reasons["contact"] == 15
    assert [s.bank_line.id for s in loan_suggestions(loan, today=D(2026, 12, 3))] == [
        str(spend.public_id)
    ]


def test_tolerance_window_and_used_lines(org: Organisation) -> None:
    loan = loan_with_13_posted(org)
    bank = chequing(org)
    posted_one, extra, too_much, too_late = import_lines(
        org,
        bank,
        [
            ("2028-02-01", "RBC LOAN PMT 0418", "-742.88"),
            ("2028-03-01", "RBC LOAN PMT 0418", "-900.00"),
            ("2028-04-20", "RBC LOAN PMT 0418", "-692.88"),
            ("2027-12-01", "RBC LOAN PMT 0418", "-692.88"),
        ],
    )
    (found,) = suggest(from_statement_line(extra))
    assert found.line.n == 15 and found.difference == Decimal("50.00")
    assert 10 <= found.reasons["amount"] < 40
    assert suggest(from_statement_line(too_much)) == []  # 207.12 above: outside 10 %
    assert suggest(from_statement_line(too_late)) == []  # 19 days after 1 Apr: outside the window
    assert suggest(from_statement_line(posted_one)) == []  # payment 13 is posted

    listed = loan_suggestions(loan, today=D(2028, 2, 2))
    assert [s.bank_line.id for s in listed] == [str(extra.public_id)]

    with org_context(org):
        LoanPosting.objects.filter(loan=loan, n=13).update(statement_line=extra)
        assert StatementLine.objects.get(pk=extra.pk).status == "uncoded"
    assert suggest(from_statement_line(extra)) == []  # already a loan posting's bank line
