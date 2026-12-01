"""Blended (annuity) schedule generator (FN-02-T06; the balloon variant FN-02-T07).

A blended loan repays a **level payment** of principal and interest:

    payment = (P − B·(1 + i)^−n) · i / (1 − (1 + i)^−n)        (i = 0: (P − B) / n)

with ``i`` the periodic rate (``rates.periodic_rate``) and ``B`` the balloon (0 without one),
rounded **half-up to the cent**. Each line:

    interest  = opening × i, half-up to the cent
    principal = payment − interest
    closing   = opening − principal

The **last payment** is ``opening + interest``: it absorbs the residual left by rounding the
payment and the interest of each line — and the balloon — so the closing balance is exactly 0.00
(the 35,000 car loan at 6.99 %: 692.88 × 59, then 692.64). A line whose payment would be more than
what is owed pays the loan off there. Dates come from ``dates.payment_dates`` (business-day roll per
loan; periodic interest is the same whatever day the payment is made).

The loop is shared with the other payment types in ``generate``; fixed-principal and
interest-only loans are generated there too (FN-02-T07).
"""

from __future__ import annotations

from numo9.finance.schedule.generate import blended_payment, generate_schedule
from numo9.finance.schedule.terms import LoanTerms, PaymentType, Schedule

__all__ = ["blended_payment", "blended_schedule"]


def blended_schedule(terms: LoanTerms) -> Schedule:
    """Every line of a blended loan, with or without a balloon (see the module docstring)."""
    if terms.payment_type is not PaymentType.BLENDED:
        raise ValueError(f"A {terms.payment_type.value} loan is not a blended loan.")
    return generate_schedule(terms)
