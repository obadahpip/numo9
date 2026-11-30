"""Loan schedule engine (FN-02) — pure Python, no ORM.

Plain parameters and dataclasses in, ``Decimal`` amounts and dates out, so the engine runs the
same in the API, in background jobs, in the what-if preview and in tests. The finance app's
models (FN-01 ``Loan``, FN-02-T03 schedule versions) call it and store what it returns.

- ``rates`` — nominal rate, compounding and payment frequency → periodic rate (FN-02-T04).
"""

from numo9.finance.schedule.rates import (
    DAYS_IN_YEAR,
    RATE_CONTEXT,
    Compounding,
    PaymentFrequency,
    as_rate,
    daily_rate,
    periodic_rate,
)

__all__ = [
    "DAYS_IN_YEAR",
    "RATE_CONTEXT",
    "Compounding",
    "PaymentFrequency",
    "as_rate",
    "daily_rate",
    "periodic_rate",
]
