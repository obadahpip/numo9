"""FN-03-T16 — property: whatever the sequence of payments, extra payments and rate changes, the
loan account's balance in the ledger equals the schedule's balance after each posting.

Hypothesis draws a loan (amount 1,000–100,000, rate 0–20 %, 6–60 monthly payments, borrowed or
lent) and a sequence of up to 8 steps — pay the next payment, record an extra payment with it
(FN-02 event, a new schedule version) and pay it, or record a rate change from the next payment —
and posts every payment through ``posting.post_payment``. After each posting: the ledger balance of
the loan account (``balances.outstanding``) equals the closing balance of the payment just posted,
the tie-out (``tieout.tie_out``) shows no difference, and the payment has exactly one journal.

``NUMO9_LOAN_POSTING_EXAMPLES`` sets the number of examples (default 1,000 — the acceptance
figure). Examples share an organisation (a new one every 40 loans: each loan has its own
sub-account in a fixed code range).
"""

from __future__ import annotations

import contextlib
import os
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.finance.models import LoanDirection, LoanPosting
from numo9.finance.posting import active_line, post_payment
from numo9.finance.schedule import ExtraPayment, RateChange
from numo9.finance.schedules import RecalculationRefused, commit
from numo9.finance.tieout import tie_out
from numo9.tenancy.context import org_context
from tests.finance_helpers import chart_org
from tests.loan_posting_helpers import active_car_loan

EXAMPLES = int(os.environ.get("NUMO9_LOAN_POSTING_EXAMPLES", "1000"))
PER_ORG = 40

loans = st.fixed_dictionaries(
    {
        "principal": st.integers(1_000, 100_000).map(lambda n: Decimal(n)),
        "rate": st.integers(0, 2000).map(lambda bp: Decimal(bp) / 100),
        "months": st.integers(6, 60),
        "lent": st.booleans(),
    }
)
steps = st.lists(
    st.one_of(
        st.just(("pay", None)),
        st.tuples(st.just("extra"), st.integers(1, 2_000).map(Decimal)),
        st.tuples(st.just("rate"), st.integers(0, 2000).map(lambda bp: Decimal(bp) / 10_000)),
    ),
    min_size=1,
    max_size=8,
)


@pytest.mark.django_db
@settings(
    max_examples=EXAMPLES,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large],
)
@given(terms=loans, sequence=steps)
def test_ledger_equals_schedule_after_each_posting(
    terms: dict[str, Any], sequence: list[tuple[str, Any]]
) -> None:
    state = _STATE
    if state.get("org") is None or state["count"] % PER_ORG == 0:
        state["org"] = chart_org(f"Property {state['count']}")
    state["count"] += 1
    org = state["org"]
    loan = active_car_loan(
        org,
        reference=f"P-{state['count']}",
        principal=terms["principal"],
        nominal_annual_rate=terms["rate"],
        term_months=terms["months"],
        direction=LoanDirection.LENT if terms["lent"] else LoanDirection.BORROWED,
    )
    sign = Decimal(1)
    n = 1
    for kind, value in sequence:
        line = active_line(loan, n)
        if line is None:
            break  # paid off
        if kind == "extra" and line.closing > 0:
            amount = min(value, line.closing)
            with contextlib.suppress(RecalculationRefused):  # refused: changes nothing
                commit(loan, ExtraPayment(line.due, amount, from_n=n), "Extra")
        elif kind == "rate":
            with contextlib.suppress(RecalculationRefused):  # refused: changes nothing
                commit(loan, RateChange(line.due, value, from_n=n), "Rate change")
            continue  # a rate change alone posts nothing
        result = post_payment(loan, n)
        assert result.created and not result.held
        posted = active_line(loan, n)
        assert posted is not None and posted.posted_journal_id == result.entry.pk
        check = tie_out(loan)
        assert check.ledger == sign * posted.closing, (n, check)
        assert check.difference == 0, check
        n += 1
    with org_context(org):
        payments = LoanPosting.objects.filter(loan=loan, kind="payment").count()
    assert payments == n - 1


_STATE: dict[str, Any] = {"org": None, "count": 0}
