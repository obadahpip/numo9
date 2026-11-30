"""Schedule generators by payment type (FN-02-T06, T07) and the recalculation loop (FN-02-T10).

One loop (``project``) makes the lines of every periodic loan; what differs between the payment
types is the **payment of a regular line** (ADR-0010 §2):

- ``blended`` — a level payment ``(P − B·v^n)·i / (1 − v^n)`` with ``v = 1/(1+i)``
  (``(P − B)/n`` at 0 %), half-up to the cent once; ``B`` is the balloon (0 without one);
- ``fixed_principal`` — the same principal ``(P − B)/n`` (half-up) every period plus the
  period's interest, so the payment falls over time;
- ``interest_only`` — the period's interest only; the whole principal is paid with the last
  payment (an interest-only loan has no separate balloon);
- ``custom`` — the lender's stated payment (``LoanTerms.payment_amount``); a payment below the
  interest due grows the balance (negative amortisation, ``ScheduleLine.negative_amortisation``).

Each line: ``interest = opening × i`` half-up to the cent (a daily-basis loan: actual/365 on the
balance from the previous actual payment date, ``daily.days_interest``);
``principal = payment − interest``; ``closing = opening − principal``. The **last payment** is
``opening + interest`` — it absorbs the rounding residual and the balloon, so the closing balance
is exactly 0.00. A line whose payment would be more than what is owed pays the loan off there (the
schedule ends early).

**Recalculation** (``project(terms, events, kept=…)``, ADR-0010 §4–§5, ``events`` module): the
``kept`` lines (the lines dated before the event and every posted line of the previous version)
are returned **unchanged** — the same objects — and the loop regenerates only the later lines from
the last kept closing balance, applying the events. The regular payment in force after the kept
lines is the one the events made at their own payment (``from_n``), re-amortised over the
remaining payments where an event says so: at the start, at a rate change, after a payment
holiday, at a restructure. An extra payment never changes the regular payment.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal, localcontext

from numo9.finance.schedule.daily import ONE_DAY, RateStep, RateTimeline, days_interest
from numo9.finance.schedule.dates import MAX_PAYMENTS, PaymentDate, payment_dates
from numo9.finance.schedule.events import (
    Event,
    ExtraPayment,
    PaymentHoliday,
    RateChange,
)
from numo9.finance.schedule.rates import DAYS_IN_YEAR, periodic_rate
from numo9.finance.schedule.terms import (
    WORK_CONTEXT,
    ZERO,
    LineStatus,
    LoanTerms,
    PaymentType,
    RateChangeBasis,
    Schedule,
    ScheduleLine,
    interest_for,
    round_cent,
)


def blended_payment(
    principal: Decimal, rate: Decimal, payments: int, balloon: Decimal = ZERO
) -> Decimal:
    """The level payment that repays ``principal`` in ``payments`` periods at periodic ``rate``
    leaving ``balloon`` to pay with the last one, half-up to the cent
    (``(principal − balloon) / payments`` at 0 %)."""
    if payments < 1:
        raise ValueError("A loan needs at least one payment.")
    with localcontext(WORK_CONTEXT):
        if rate == 0:
            return round_cent((principal - balloon) / payments)
        discount = (1 + rate) ** -payments
        return round_cent((principal - balloon * discount) * rate / (1 - discount))


def principal_instalment(principal: Decimal, payments: int, balloon: Decimal = ZERO) -> Decimal:
    """The principal repaid each period by a fixed-principal loan: ``(P − B)/n`` half-up."""
    if payments < 1:
        raise ValueError("A loan needs at least one payment.")
    with localcontext(WORK_CONTEXT):
        return round_cent((principal - balloon) / payments)


@dataclass(frozen=True)
class _Plan:
    """How regular payments are made from some payment on (a restructure changes it)."""

    payment_type: PaymentType
    payment_amount: Decimal | None
    balloon: Decimal

    def regular(self, balance: Decimal, rate: Decimal, remaining: int) -> Decimal:
        """What a regular line pays before its interest is known: the level payment (blended,
        custom), the principal instalment (fixed principal) or 0 (interest-only)."""
        balloon = min(self.balloon, max(balance, ZERO))
        if self.payment_type is PaymentType.BLENDED:
            return blended_payment(balance, rate, remaining, balloon)
        if self.payment_type is PaymentType.CUSTOM:
            if self.payment_amount is None:  # LoanTerms / Restructure refuse this
                raise ValueError("A custom payment loan needs the lender's payment amount.")
            return self.payment_amount
        if self.payment_type is PaymentType.FIXED_PRINCIPAL:
            return principal_instalment(balance, remaining, balloon)
        return ZERO

    def line_payment(self, regular: Decimal, interest: Decimal) -> Decimal:
        """The scheduled payment of a regular (not last) line."""
        if self.payment_type is PaymentType.FIXED_PRINCIPAL:
            return regular + interest
        if self.payment_type is PaymentType.INTEREST_ONLY:
            return interest
        return regular


def regular_payment(terms: LoanTerms, balance: Decimal, rate: Decimal, remaining: int) -> Decimal:
    """The regular payment of ``terms`` for ``balance`` over ``remaining`` payments."""
    return _Plan(terms.payment_type, terms.payment_amount, terms.balloon).regular(
        balance, rate, remaining
    )


#: Payment types whose regular payment is level (the headline payment of the schedule); the
#: others' headline is their first payment.
_LEVEL = frozenset({PaymentType.BLENDED, PaymentType.CUSTOM})


class _Timeline:
    """Payment dates and period starts of a loan, extended on demand (a restructure can make the
    schedule longer)."""

    def __init__(self, terms: LoanTerms) -> None:
        self.terms = terms
        self._dates: list[PaymentDate] = []

    def date(self, n: int) -> PaymentDate:
        if n > len(self._dates):
            if n > MAX_PAYMENTS:
                raise ValueError(f"A schedule has at most {MAX_PAYMENTS} payments.")
            count = min(MAX_PAYMENTS, max(n, 2 * len(self._dates), self.terms.payments))
            self._dates = payment_dates(
                self.terms.first_payment_date,
                self.terms.payment_frequency,
                count,
                business_day_roll=self.terms.business_day_roll,
                calendar=self.terms.calendar,
            )
        return self._dates[n - 1]

    def period_start(self, n: int) -> dt.date | None:
        """When period ``n`` starts: the disbursement (``None`` when unknown), then the previous
        contractual date."""
        return self.terms.disbursement_date if n == 1 else self.date(n - 1).due

    def first_due_on_or_after(self, day: dt.date, last: int) -> int | None:
        for n in range(1, last + 1):
            if self.date(n).due >= day:
                return n
        return None

    def first_starting_on_or_after(self, day: dt.date, last: int) -> int | None:
        for n in range(1, last + 1):
            start = self.period_start(n)
            if start is not None and start >= day:
                return n
        return None


def natural_from(terms: LoanTerms, event: Event, payments: int | None = None) -> int | None:
    """The first payment ``event`` changes when nothing before it is kept: for a rate change the
    first period starting on or after its date, for the others the first payment due on or after
    it — ``None`` past the end of the schedule (``payments`` long)."""
    timeline = _Timeline(terms)
    last = payments or terms.payments
    if isinstance(event, RateChange):
        return timeline.first_starting_on_or_after(event.date, last)
    return timeline.first_due_on_or_after(event.date, last)


def resolve_from(terms: LoanTerms, event: Event, kept: int, payments: int | None = None) -> int:
    """``from_n`` to record with a new ``event`` when ``kept`` lines stay unchanged: its natural
    payment, but never a kept one. Refuses an event after the end of the schedule."""
    last = payments or terms.payments
    natural = natural_from(terms, event, last)
    if natural is None:
        if isinstance(event, RateChange):
            raise ValueError(
                f"The rate change of {event.date.isoformat()} is after the last payment period; "
                "it changes nothing."
            )
        raise ValueError(
            f"{event.date.isoformat()} is after the last payment; there is nothing to change."
        )
    if kept >= last:
        raise ValueError("Every payment of this schedule is kept (posted); nothing can change.")
    return max(natural, kept + 1)


@dataclass
class _Effects:
    """What the events do, payment by payment."""

    payments: int
    reamortise: set[int] = field(default_factory=lambda: {1})
    rates: list[tuple[int, int, Decimal]] = field(default_factory=list)  # (from, order, rate)
    plans: list[tuple[int, int, _Plan]] = field(default_factory=list)
    skipped: set[int] = field(default_factory=set)
    lump: dict[int, Decimal] = field(default_factory=dict)
    recurring: list[tuple[int, dt.date | None, Decimal]] = field(default_factory=list)
    splits: dict[int, tuple[dt.date, Decimal, Decimal]] = field(default_factory=dict)
    day_steps: list[RateStep] = field(default_factory=list)

    def rate(self, n: int, base: Decimal) -> Decimal:
        found = base
        for start, _, rate in sorted(self.rates, key=lambda r: (r[0], r[1])):
            if start <= n:
                found = rate
        return found

    def plan(self, n: int, base: _Plan) -> _Plan:
        found = base
        for start, _, plan in sorted(self.plans, key=lambda p: (p[0], p[1])):
            if start <= n:
                found = plan
        return found

    def extra_for(self, n: int, due: dt.date) -> Decimal:
        amount = self.lump.get(n, ZERO)
        for start, until, each in self.recurring:
            if start <= n and (until is None or due <= until):
                amount += each
        return amount


def _effects(terms: LoanTerms, events: Sequence[Event], kept: int) -> _Effects:
    timeline = _Timeline(terms)
    effects = _Effects(payments=terms.payments)
    base_plan = _Plan(terms.payment_type, terms.payment_amount, terms.balloon)
    ordered = sorted(enumerate(events), key=lambda e: (e[1].date, e[0]))
    for order, event in ordered:
        start = event.from_n or resolve_from(terms, event, kept, effects.payments)
        if isinstance(event, RateChange):
            effects.rates.append((start, order, event.nominal_rate))
            effects.reamortise.add(start)
            effects.day_steps.append(RateStep(event.date, event.nominal_rate))
            split = start - 1
            period_start = timeline.period_start(split) if split >= 1 else None
            if (
                terms.rate_change_basis is RateChangeBasis.SPLIT_BY_DAYS
                and not terms.daily_basis
                and split > kept
                and period_start is not None
                and period_start < event.date < timeline.date(split).due
            ):
                old = effects.rate(split, terms.nominal_rate)
                effects.splits[split] = (event.date, old, event.nominal_rate)
        elif isinstance(event, ExtraPayment):
            if event.recurring:
                effects.recurring.append((start, event.until, event.amount))
            else:
                effects.lump[start] = effects.lump.get(start, ZERO) + event.amount
        elif isinstance(event, PaymentHoliday):
            skipped = range(start, start + event.payments)
            if skipped[-1] >= effects.payments:
                raise ValueError(
                    "A payment holiday can't skip the last payment; the loan would never be "
                    "repaid. Restructure the loan to extend its term instead."
                )
            effects.skipped.update(skipped)
            effects.reamortise.add(skipped[-1] + 1)
        else:  # Restructure
            current = effects.plan(start, base_plan)
            payment_type = event.payment_type or current.payment_type
            effects.plans.append(
                (
                    start,
                    order,
                    _Plan(
                        payment_type,
                        event.payment_amount
                        if event.payment_amount is not None
                        else current.payment_amount,
                        ZERO if payment_type is PaymentType.INTEREST_ONLY else current.balloon,
                    ),
                )
            )
            if event.nominal_rate is not None:
                effects.rates.append((start, order, event.nominal_rate))
                effects.day_steps.append(RateStep(event.date, event.nominal_rate))
            if event.remaining_payments is not None:
                effects.payments = start - 1 + event.remaining_payments
                if effects.payments > MAX_PAYMENTS:
                    raise ValueError(f"A schedule has at most {MAX_PAYMENTS} payments.")
            effects.reamortise.add(start)
    if any(n >= effects.payments for n in effects.skipped):
        raise ValueError("A payment holiday can't skip the last payment.")
    return effects


def project(
    terms: LoanTerms,
    events: Sequence[Event] = (),
    *,
    kept: Sequence[ScheduleLine] = (),
) -> Schedule:
    """The schedule of ``terms`` with ``events`` applied; the ``kept`` lines (1 … k, in order)
    are returned unchanged and only the later lines are generated (module docstring)."""
    for k, line in enumerate(kept, start=1):
        if line.n != k:
            raise ValueError("Kept lines must be the schedule's first lines, in order.")
    effects = _effects(terms, events, len(kept))
    timeline = _Timeline(terms)
    base_plan = _Plan(terms.payment_type, terms.payment_amount, terms.balloon)
    day_rates = RateTimeline(terms.nominal_rate, effects.day_steps)
    total = effects.payments
    lines: list[ScheduleLine] = []
    payments: list[Decimal] = []
    balance = terms.principal
    cumulative = ZERO
    previous_date = terms.disbursement_date
    nominal: Decimal | None = None
    rate = regular = ZERO
    for n in range(1, total + 1):
        when = timeline.date(n)
        plan = effects.plan(n, base_plan)
        in_force = effects.rate(n, terms.nominal_rate)
        if in_force != nominal:
            nominal = in_force
            rate = periodic_rate(nominal, terms.compounding, terms.payment_frequency)
        opening = kept[n - 1].opening if n <= len(kept) else balance
        if n in effects.reamortise:
            regular = plan.regular(opening, rate, total - n + 1)
            if plan.payment_type in _LEVEL and (not payments or payments[-1] != regular):
                payments.append(regular)
            if (
                n == 1
                and not kept
                and plan.payment_type is PaymentType.BLENDED
                and regular <= interest_for(opening, rate)
            ):
                raise ValueError(
                    f"A payment of {regular} doesn't cover the first period's interest; "
                    "the loan amount is too small for this many payments."
                )
        if n <= len(kept):
            line = kept[n - 1]
            lines.append(line)
            balance, cumulative, previous_date = line.closing, line.cumulative_interest, line.date
            if balance == ZERO:
                break
            continue
        if terms.daily_basis and previous_date is not None:
            interest = days_interest(balance, previous_date, when.date - ONE_DAY, day_rates)
        elif n in effects.splits:
            interest = _split_interest(balance, timeline, n, effects.splits[n])
        else:
            interest = interest_for(balance, rate)
        status = LineStatus.SCHEDULED
        extra = ZERO
        if n in effects.skipped:
            paid, status = ZERO, LineStatus.SKIPPED
        else:
            paid = plan.line_payment(regular, interest)
            extra = effects.extra_for(n, when.due)
            if n == total or balance + interest <= paid + extra:
                paid, extra = balance + interest, ZERO
        principal = paid + extra - interest
        cumulative += interest
        lines.append(
            ScheduleLine(
                n=n,
                due=when.due,
                date=when.date,
                opening=balance,
                payment=paid + extra,
                interest=interest,
                principal=principal,
                closing=balance - principal,
                cumulative_interest=cumulative,
                extra=extra,
                status=status,
            )
        )
        balance -= principal
        previous_date = when.date
        if balance == ZERO:
            break
    first_rate = periodic_rate(terms.nominal_rate, terms.compounding, terms.payment_frequency)
    headline = payments[0] if terms.payment_type in _LEVEL and payments else lines[0].payment
    return Schedule(
        terms=terms,
        periodic_rate=first_rate,
        payment=headline,
        lines=tuple(lines),
        payments=tuple(payments),
    )


@dataclass(frozen=True)
class Continuation:
    """The state of a schedule at payment ``n`` (the first one after the ``kept`` lines): enough
    for a client to regenerate the rest instantly (the TypeScript what-if preview, FN-02-T13).

    ``exact`` is true when nothing recorded changes the schedule from ``n`` on (no later rate
    change, holiday, restructure or extra payment, not daily-basis): then the preview's lines are
    the server's to the cent; otherwise the preview is approximate until the server confirms."""

    n: int
    balance: Decimal
    cumulative_interest: Decimal
    periodic_rate: Decimal
    regular: Decimal
    payment_type: PaymentType
    payments: int
    dates: tuple[PaymentDate, ...]
    exact: bool


def continuation(
    terms: LoanTerms, events: Sequence[Event] = (), *, kept: Sequence[ScheduleLine] = ()
) -> Continuation | None:
    """The state after ``kept`` (``None`` when the kept lines already pay the loan off)."""
    if kept and kept[-1].closing == ZERO:
        return None
    effects = _effects(terms, events, len(kept))
    timeline = _Timeline(terms)
    base_plan = _Plan(terms.payment_type, terms.payment_amount, terms.balloon)
    start = len(kept) + 1
    total = effects.payments
    balance = kept[-1].closing if kept else terms.principal
    rate = regular = ZERO
    for n in range(1, start + 1):
        plan = effects.plan(n, base_plan)
        rate = periodic_rate(
            effects.rate(n, terms.nominal_rate), terms.compounding, terms.payment_frequency
        )
        if n in effects.reamortise:
            opening = kept[n - 1].opening if n <= len(kept) else balance
            regular = plan.regular(opening, rate, total - n + 1)
    exact = not (
        terms.daily_basis
        or any(n > start for n in effects.reamortise)
        or any(n >= start for n in effects.skipped)
        or any(n >= start for n in effects.lump)
        or effects.recurring
        or any(n >= start for n in effects.splits)
        or any(s > start for s, _, _ in effects.plans)
    )
    return Continuation(
        n=start,
        balance=balance,
        cumulative_interest=kept[-1].cumulative_interest if kept else ZERO,
        periodic_rate=rate,
        regular=regular,
        payment_type=effects.plan(start, base_plan).payment_type,
        payments=total,
        dates=tuple(timeline.date(n) for n in range(start, total + 1)),
        exact=exact,
    )


def _split_interest(
    balance: Decimal, timeline: _Timeline, n: int, split: tuple[dt.date, Decimal, Decimal]
) -> Decimal:
    """A period a rate change falls in, split by days (ADR-0010 §4): ``opening × j_old ×
    d_old / 365 + opening × j_new × d_new / 365``, rounded once."""
    day, old, new = split
    start = timeline.period_start(n)
    if start is None:  # _effects never splits a period without a start date
        raise ValueError("The first period has no start date to split by days.")
    end = timeline.date(n).due
    with localcontext(WORK_CONTEXT):
        exact = balance * (old * (day - start).days + new * (end - day).days) / DAYS_IN_YEAR
        return round_cent(exact)


def generate_schedule(terms: LoanTerms) -> Schedule:
    """Every line of a periodic loan of any payment type (see the module docstring)."""
    return project(terms)


def fixed_principal_schedule(terms: LoanTerms) -> Schedule:
    """Every line of a fixed-principal loan: ``(P − B)/n`` principal plus the period's interest."""
    if terms.payment_type is not PaymentType.FIXED_PRINCIPAL:
        raise ValueError(f"A {terms.payment_type.value} loan is not a fixed-principal loan.")
    return generate_schedule(terms)


def interest_only_schedule(terms: LoanTerms) -> Schedule:
    """Every line of an interest-only loan: interest each period, the principal with the last."""
    if terms.payment_type is not PaymentType.INTEREST_ONLY:
        raise ValueError(f"A {terms.payment_type.value} loan is not an interest-only loan.")
    return generate_schedule(terms)
