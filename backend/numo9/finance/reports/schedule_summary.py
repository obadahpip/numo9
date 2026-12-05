"""Loan schedule summary and 12-month cash requirement (FN-05-T05).

``schedule_summary(organisation, as_of)`` → ``ScheduleSummaryReport``: one ``LoanSummary`` per loan
in the report (the continuity's loans: non-draft, with a loan account, started on or before
``as_of``), borrowed and lent apart, from the loan's **active** schedule version:

- ``balance`` — the schedule's balance at the end of ``as_of`` (``continuity.schedule_balance_on``:
  the amount financed less the principal posted by then; a line of credit's draws less repayments);
- ``rate`` — the nominal annual rate (%) in force on ``as_of`` (the last rate change on or before
  it, else the loan's rate);
- ``next_date`` / ``next_payment`` — the first schedule line dated after ``as_of``;
- ``maturity`` — the last line's date;
- over the **next 12 months** (lines dated after ``as_of`` up to the same day a year later,
  whatever their status today — the requirement as it stood on ``as_of``; skipped lines, a payment
  holiday, count nothing): ``payments`` (count), ``principal``, ``interest`` and ``cash`` =
  principal + interest (the payments);
- ``months`` — the same figures per calendar month (the 12-month cash requirement by month; the
  month of ``as_of`` holds only the days after it).

A line of credit has no schedule: its balance shows, its 12-month figures are 0 (``scheduled``
False). Figures are in the loan's currency (``currency``); the report totals add the base-currency
loans only and say how many foreign-currency loans were left out (a foreign loan is converted at the
``as_of`` rate when one exists — R-02). Nothing here posts and no book applies: a schedule is the
same in both books.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from numo9.tenancy.context import org_context

from .continuity import horizon, report_loans, schedule_balance_on

ZERO = Decimal("0.00")
CENT = Decimal("0.01")


def _cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class LoanSummary:
    loan: Any
    balance: Decimal = ZERO
    rate: Decimal = ZERO
    next_date: dt.date | None = None
    next_payment: Decimal | None = None
    maturity: dt.date | None = None
    payments: int = 0
    principal: Decimal = ZERO
    interest: Decimal = ZERO
    scheduled: bool = True
    #: Rate to the base currency on ``as_of`` (1 for a base-currency loan; None: no rate).
    fx_rate: Decimal | None = Decimal(1)
    months: dict[dt.date, list[Decimal]] = field(default_factory=dict)

    @property
    def cash(self) -> Decimal:
        return self.principal + self.interest

    def base(self, value: Decimal) -> Decimal:
        return value if self.fx_rate in (None, 1) else _cents(value * self.fx_rate)

    def as_dict(self) -> dict[str, Any]:
        loan = self.loan
        return {
            "loan": str(loan.public_id),
            "label": loan.label,
            "direction": loan.direction,
            "currency": loan.currency,
            "balance": f"{self.balance:.2f}",
            "rate": f"{self.rate:.4f}",
            "next_date": self.next_date.isoformat() if self.next_date else None,
            "next_payment": None if self.next_payment is None else f"{self.next_payment:.2f}",
            "maturity": self.maturity.isoformat() if self.maturity else None,
            "payments": self.payments,
            "principal": f"{self.principal:.2f}",
            "interest": f"{self.interest:.2f}",
            "cash": f"{self.cash:.2f}",
            "scheduled": self.scheduled,
            "months": [
                {"month": m.strftime("%Y-%m"), "principal": f"{p:.2f}", "interest": f"{i:.2f}"}
                for m, (p, i) in sorted(self.months.items())
            ],
        }


@dataclass
class ScheduleSummaryReport:
    as_of: dt.date
    loans: list[LoanSummary]
    #: Foreign-currency loans without a rate on ``as_of``: left out of the totals.
    unconverted: int = 0

    def of(self, direction: str) -> list[LoanSummary]:
        return [s for s in self.loans if s.loan.direction == direction]

    def total(self, direction: str, name: str) -> Decimal:
        return sum(
            (s.base(getattr(s, name)) for s in self.of(direction) if s.fx_rate is not None), ZERO
        )

    def month_totals(self, direction: str) -> dict[dt.date, list[Decimal]]:
        out: dict[dt.date, list[Decimal]] = {m: [ZERO, ZERO] for m in months_after(self.as_of)}
        for summary in self.of(direction):
            if summary.fx_rate is None:
                continue
            for month, (principal, interest) in summary.months.items():
                out[month][0] += summary.base(principal)
                out[month][1] += summary.base(interest)
        return out

    def as_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "loans": [s.as_dict() for s in self.loans],
            "totals": {
                direction: {
                    name: f"{self.total(direction, name):.2f}"
                    for name in ("balance", "principal", "interest", "cash")
                }
                for direction in ("borrowed", "lent")
            },
            "unconverted": self.unconverted,
        }


def months_after(as_of: dt.date) -> list[dt.date]:
    """First days of the months of the 12-month window (the month of ``as_of`` first, and the
    month of its anniversary when the window ends inside it)."""
    end = horizon(as_of)
    months, day = [], as_of.replace(day=1)
    while day <= end:
        months.append(day)
        day = (day.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    if as_of.day == _month_end(as_of) and months:
        months = months[1:]  # nothing is left of the month of as_of
    return months


def _month_end(day: dt.date) -> int:
    nxt = (day.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return (nxt - dt.timedelta(days=1)).day


def rate_on(loan: Any, day: dt.date) -> Decimal:
    from numo9.finance.models import LoanRateChange

    with org_context(loan.organisation):
        change = (
            LoanRateChange.objects.filter(loan=loan, effective_date__lte=day)
            .order_by("-effective_date", "-pk")
            .first()
        )
    return Decimal(change.new_rate if change is not None else loan.nominal_annual_rate)


def _summarise(organisation: Any, loan: Any, as_of: dt.date, base: str) -> LoanSummary:
    from numo9.finance.models import LoanScheduleLine, LoanScheduleVersion, ScheduleLineStatus

    summary = LoanSummary(loan, balance=schedule_balance_on(loan, as_of), rate=rate_on(loan, as_of))
    summary.months = {m: [ZERO, ZERO] for m in months_after(as_of)}
    if loan.currency and loan.currency.upper() != base:
        from numo9.currencies.rates import RateMissing, resolve_rate

        try:
            summary.fx_rate = resolve_rate(organisation, loan.currency, as_of).rate
        except RateMissing:
            summary.fx_rate = None
    with org_context(organisation):
        if (
            loan.is_revolving
            or not LoanScheduleVersion.objects.filter(loan=loan, active=True).exists()
        ):
            summary.scheduled = False
            return summary
        lines = list(
            LoanScheduleLine.objects.filter(
                organisation=organisation, version__loan=loan, version__active=True
            )
            .order_by("n")
            .values("date", "principal", "interest", "payment", "status")
        )
    if lines:
        summary.maturity = lines[-1]["date"]
    end = horizon(as_of)
    for line in lines:
        if line["date"] <= as_of or line["status"] == ScheduleLineStatus.SKIPPED:
            continue
        if summary.next_date is None:
            summary.next_date, summary.next_payment = line["date"], Decimal(line["payment"])
        if line["date"] > end:
            continue
        principal, interest = Decimal(line["principal"]), Decimal(line["interest"])
        summary.payments += 1
        summary.principal += principal
        summary.interest += interest
        month = line["date"].replace(day=1)
        bucket = summary.months.setdefault(month, [ZERO, ZERO])
        bucket[0] += principal
        bucket[1] += interest
    return summary


def schedule_summary(organisation: Any, as_of: dt.date) -> ScheduleSummaryReport:
    """Every loan's schedule summary and next-12-months cash requirement (module docstring)."""
    from numo9.currencies.rates import base_currency

    base = base_currency(organisation).upper()
    loans = report_loans(organisation, as_of)
    summaries = [_summarise(organisation, loan, as_of, base) for loan in loans]
    summaries = [s for s in summaries if s.balance or s.payments or s.loan.status == "active"]
    return ScheduleSummaryReport(
        as_of, summaries, unconverted=sum(1 for s in summaries if s.fx_rate is None)
    )


__all__ = ["LoanSummary", "ScheduleSummaryReport", "months_after", "rate_on", "schedule_summary"]
