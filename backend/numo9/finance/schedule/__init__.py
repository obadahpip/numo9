"""Loan schedule engine (FN-02) — pure Python, no ORM.

Plain parameters and dataclasses in, ``Decimal`` amounts and dates out, so the engine runs the
same in the API, in background jobs, in the what-if preview and in tests. The finance app's
models (FN-01 ``Loan``, FN-02-T03 schedule versions) call it and store what it returns.

- ``rates`` — nominal rate, compounding and payment frequency → periodic rate (FN-02-T04);
- ``dates`` — payment dates by frequency, month-end clipping, business-day roll (FN-02-T05);
- ``terms`` — ``LoanTerms`` in, ``Schedule`` / ``ScheduleLine`` out, half-up cent rounding;
- ``blended`` — level (annuity) payment schedule with the final-payment residual (FN-02-T06).
"""

from numo9.finance.schedule.blended import blended_payment, blended_schedule
from numo9.finance.schedule.dates import (
    FEDERAL_CALENDAR,
    BusinessCalendar,
    PaymentDate,
    WeekendCalendar,
    payment_dates,
    roll_forward,
)
from numo9.finance.schedule.rates import (
    DAYS_IN_YEAR,
    RATE_CONTEXT,
    Compounding,
    PaymentFrequency,
    as_rate,
    daily_rate,
    periodic_rate,
)
from numo9.finance.schedule.terms import (
    CENT,
    LoanTerms,
    PaymentType,
    Schedule,
    ScheduleLine,
    interest_for,
    round_cent,
)

__all__ = [
    "CENT",
    "DAYS_IN_YEAR",
    "FEDERAL_CALENDAR",
    "RATE_CONTEXT",
    "BusinessCalendar",
    "Compounding",
    "LoanTerms",
    "PaymentDate",
    "PaymentFrequency",
    "PaymentType",
    "Schedule",
    "ScheduleLine",
    "WeekendCalendar",
    "as_rate",
    "blended_payment",
    "blended_schedule",
    "daily_rate",
    "interest_for",
    "payment_dates",
    "periodic_rate",
    "roll_forward",
    "round_cent",
]
