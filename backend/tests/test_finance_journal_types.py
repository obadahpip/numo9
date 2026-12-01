"""FN-03-T02 — the loan journal types are in the C-03 catalogue.

Acceptance: ``loan_payment``, ``loan_accrual`` and ``loan_disbursement`` are journal types
(``JournalType``) with their labels, accepted by the posting engine (the column stays open at the
database, the field's choices list them) and not "manual" — the expense-journal rules and the
approval gate of manual journals don't apply; the FN-01 disbursement now posts as
``loan_disbursement``.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.finance.disbursement import disburse
from numo9.ledger.models import JournalEntry, JournalType
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.tenancy.context import org_context
from tests.finance_helpers import account, car_loan, chart_org

LOAN_TYPES = {
    "loan_disbursement": "Loan disbursement",
    "loan_payment": "Loan payment",
    "loan_accrual": "Loan interest accrual",
}


def test_the_loan_types_are_registered_with_their_labels() -> None:
    choices = dict(JournalType.choices)
    for value, label in LOAN_TYPES.items():
        assert str(choices[value]) == label
    assert {str(t.value) for t in JournalType} >= set(LOAN_TYPES)
    field = JournalEntry._meta.get_field("type")
    values = {value for value, _label in (field.choices or ())}
    assert values >= set(LOAN_TYPES)
    assert all(len(value) <= (field.max_length or 0) for value in LOAN_TYPES)


@pytest.mark.django_db
def test_each_loan_type_posts_through_the_engine() -> None:
    org = chart_org()
    bank, expense, liability = (account(org, code) for code in ("1010", "6050", "2700"))
    with org_context(org):
        for kind in (JournalType.LOAN_PAYMENT, JournalType.LOAN_ACCRUAL):
            entry = post_journal(
                JournalSpec(
                    date=dt.date(2026, 12, 1),
                    type=kind,
                    source_type="finance.loan",
                    lines=(
                        LineSpec(liability, debit=Decimal("489.00")),
                        LineSpec(expense, debit=Decimal("203.88")),
                        LineSpec(bank, credit=Decimal("692.88")),
                    ),
                ),
                organisation=org,
                user=None,
            )
            assert entry.type == kind and entry.status == "posted"
            assert str(entry.get_type_display()) == LOAN_TYPES[kind]


@pytest.mark.django_db
def test_the_disbursement_posts_as_loan_disbursement() -> None:
    org = chart_org()
    done = disburse(car_loan(org))
    assert done.disbursement_entry is not None
    assert done.disbursement_entry.type == JournalType.LOAN_DISBURSEMENT
