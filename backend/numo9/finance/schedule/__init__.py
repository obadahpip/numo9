"""Loan schedule engine (FN-02) — pure Python, no ORM.

Plain parameters and dataclasses in, ``Decimal`` amounts and dates out, so the engine runs the
same in the API, in background jobs, in the what-if preview and in tests. The finance app's
models (FN-01 ``Loan``, FN-02-T03 schedule versions) call it and store what it returns.

- ``rates`` — nominal rate, compounding and payment frequency → periodic rate (FN-02-T04);
- ``dates`` — payment dates by frequency, month-end clipping, business-day roll (FN-02-T05);
- ``terms`` — ``LoanTerms`` in, ``Schedule`` / ``ScheduleLine`` out, half-up cent rounding;
- ``blended`` — level (annuity) payment schedule with the final-payment residual (FN-02-T06);
- ``daily`` — actual/365 interest on daily balances; the line-of-credit schedule (FN-02-T08);
- ``summary`` — payment, count, totals, payoff date, YTD and remaining interest (FN-02-T09);
- ``diff`` — what changed between two versions: changed lines, totals delta (FN-02-T12);
- ``events`` — rate change, extra payment, payment holiday, restructure (FN-02-T10);
- ``generate`` — the shared loop and the balloon, fixed-principal, interest-only and custom
  payment variants (FN-02-T07); ``project`` regenerates a schedule after its kept (posted)
  lines with the events applied (FN-02-T10).
"""

from numo9.finance.schedule.blended import blended_schedule
from numo9.finance.schedule.daily import (
    BalanceEvent,
    DailyLine,
    DailySchedule,
    RateStep,
    RateTimeline,
    days_interest,
    loc_schedule,
)
from numo9.finance.schedule.dates import (
    FEDERAL_CALENDAR,
    BusinessCalendar,
    PaymentDate,
    WeekendCalendar,
    payment_dates,
    roll_forward,
)
from numo9.finance.schedule.diff import (
    ChangeKind,
    LineChange,
    ScheduleDiff,
    Totals,
    TotalsDelta,
    diff,
)
from numo9.finance.schedule.events import (
    Event,
    EventKind,
    ExtraPayment,
    PaymentHoliday,
    RateChange,
    Restructure,
)
from numo9.finance.schedule.generate import (
    Continuation,
    blended_payment,
    continuation,
    fixed_principal_schedule,
    generate_schedule,
    interest_only_schedule,
    natural_from,
    principal_instalment,
    project,
    resolve_from,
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
from numo9.finance.schedule.summary import ScheduleSummary, fiscal_year_start, summarise
from numo9.finance.schedule.terms import (
    CENT,
    LineStatus,
    LoanTerms,
    PaymentType,
    RateChangeBasis,
    Schedule,
    ScheduleLine,
    interest_for,
    round_cent,
)

__all__ = [
    "Continuation",
    "continuation",
    "ChangeKind",
    "LineChange",
    "ScheduleDiff",
    "Totals",
    "TotalsDelta",
    "diff",
    "Event",
    "EventKind",
    "ExtraPayment",
    "LineStatus",
    "PaymentHoliday",
    "RateChange",
    "RateChangeBasis",
    "Restructure",
    "natural_from",
    "project",
    "resolve_from",
    "ScheduleSummary",
    "fiscal_year_start",
    "summarise",
    "BalanceEvent",
    "DailyLine",
    "DailySchedule",
    "RateStep",
    "RateTimeline",
    "days_interest",
    "loc_schedule",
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
    "fixed_principal_schedule",
    "generate_schedule",
    "interest_for",
    "interest_only_schedule",
    "payment_dates",
    "periodic_rate",
    "principal_instalment",
    "roll_forward",
    "round_cent",
]
