"""FN-02-T11 — cross-check harness: the Decimal engine against numpy-financial (float ``pmt``,
``ipmt``, ``fv``) on random loans, tolerance **0.005 per line before rounding**.

For every random loan (blended with or without a balloon, fixed principal, interest-only; any
compounding and payment frequency; 0 %–30 %; 1–360 payments):

1. blended: the engine's payment is numpy-financial's ``pmt(i, n, −P, B)`` rounded — within half a
   cent of the unrounded float;
2. every line: the engine's interest is numpy-financial's ``ipmt(i, 1, remaining, −opening, B)``
   on the same opening balance rounded — within half a cent;
3. every line but the last: the engine's closing balance is numpy-financial's
   ``fv(i, 1, payment, −opening)`` (the float balance after that payment) within half a cent;
4. the whole path: after ``k`` payments the engine's balance is within the accumulated half-cents
   ``0.005 · Σ (1+i)^m`` of numpy-financial's ``fv(i, k, payment, −P)`` (blended loans, before
   any early payoff) — rounding never drifts more than the per-line rule allows.

``NUMO9_LOAN_CROSSCHECK_EXAMPLES`` sets the number of random loans (default **10,000**, the FN-02
acceptance figure; a smaller number gives a quick local run).
"""

from __future__ import annotations

import datetime as dt
import os
from decimal import Decimal

import numpy as np
import numpy_financial as npf
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.finance.schedule import (
    Compounding,
    LoanTerms,
    PaymentFrequency,
    PaymentType,
    Schedule,
    generate_schedule,
)

D = Decimal
EXAMPLES = int(os.environ.get("NUMO9_LOAN_CROSSCHECK_EXAMPLES", "10000"))
HALF_CENT = 0.005
FLOAT_SLACK = 1e-6  # doubles carry ~16 digits: 5,000,000.00 has ~1e-9 of float noise


@settings(
    max_examples=EXAMPLES,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
    database=None,
)
@given(
    principal=st.decimals(min_value=D("100.00"), max_value=D("5000000.00"), places=2),
    rate=st.decimals(min_value=D("0"), max_value=D("0.30"), places=4),
    payments=st.integers(min_value=1, max_value=360),
    compounding=st.sampled_from(list(Compounding)),
    frequency=st.sampled_from(list(PaymentFrequency)),
    payment_type=st.sampled_from(
        [PaymentType.BLENDED, PaymentType.FIXED_PRINCIPAL, PaymentType.INTEREST_ONLY]
    ),
    balloon_share=st.sampled_from([D("0"), D("0"), D("0.1"), D("0.25"), D("0.5")]),
)
def test_engine_agrees_with_numpy_financial(
    principal: Decimal,
    rate: Decimal,
    payments: int,
    compounding: Compounding,
    frequency: PaymentFrequency,
    payment_type: PaymentType,
    balloon_share: Decimal,
) -> None:
    balloon = D("0.00")
    if payment_type is not PaymentType.INTEREST_ONLY:
        balloon = (principal * balloon_share).quantize(D("0.01"))
    terms = LoanTerms(
        principal,
        rate,
        payments,
        dt.date(2027, 1, 15),
        compounding,
        frequency,
        payment_type,
        balloon,
    )
    try:
        schedule = generate_schedule(terms)
    except ValueError as refused:  # a rounded payment that can't cover the first interest
        assert "doesn't cover" in str(refused)
        return
    with np.errstate(divide="ignore", invalid="ignore"):  # npf works both branches at 0 %
        _compare(schedule, principal, payments, payment_type, balloon)


def _compare(
    schedule: Schedule,
    principal: Decimal,
    payments: int,
    payment_type: PaymentType,
    balloon: Decimal,
) -> None:
    i = float(schedule.periodic_rate)
    lines = schedule.lines
    b = float(balloon)
    n = len(lines)
    opening = np.array([float(ln.opening) for ln in lines])
    paid = np.array([float(ln.payment) for ln in lines])
    interest = np.array([float(ln.interest) for ln in lines])
    closing = np.array([float(ln.closing) for ln in lines])
    remaining = np.array([payments - ln.n + 1 for ln in lines])

    # 1. the payment
    if payment_type is PaymentType.BLENDED:
        unrounded = float(npf.pmt(i, payments, -float(principal), b))
        assert abs(float(schedule.payment) - unrounded) <= HALF_CENT + FLOAT_SLACK

    # 2. each line's interest on the same opening balance
    reference_interest = np.asarray(npf.ipmt(i, 1, remaining, -opening, np.minimum(b, opening)))
    gap = np.abs(interest - reference_interest)
    assert gap.max() <= HALF_CENT + FLOAT_SLACK, (int(gap.argmax()) + 1, float(gap.max()))

    # 3. each line's closing balance for the same opening and payment
    if n > 1:
        reference_closing = np.asarray(npf.fv(i, 1, paid[:-1], -opening[:-1]))
        gap = np.abs(closing[:-1] - reference_closing)
        assert gap.max() <= HALF_CENT + FLOAT_SLACK, (int(gap.argmax()) + 1, float(gap.max()))

    # 4. the path: rounding drift stays within the accumulated half-cents
    if payment_type is PaymentType.BLENDED and n == payments and n > 1:
        k = np.arange(1, n)
        path = np.asarray(npf.fv(i, k, float(schedule.payment), -float(principal)))
        allowance = HALF_CENT * np.array([((1 + i) ** np.arange(m)).sum() for m in k])
        drift = np.abs(closing[:-1] - path)
        assert (drift <= allowance + FLOAT_SLACK * k).all(), float(drift.max())
