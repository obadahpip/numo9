"""FN-02-T10 — recalculation engine: rate change, extra payment (lump / recurring), payment holiday,
restructure. Lines kept (dated before the event, posted) come back unchanged; only later lines are
regenerated. The rate-change and early-repayment fixtures' post-event lines match line by line;
a Hypothesis property checks the posted-prefix invariant on random loans and events."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from numo9.finance.schedule import (
    Compounding,
    Event,
    ExtraPayment,
    LineStatus,
    LoanTerms,
    PaymentFrequency,
    PaymentHoliday,
    PaymentType,
    RateChange,
    RateChangeBasis,
    Restructure,
    generate_schedule,
    natural_from,
    project,
    resolve_from,
)
from tests.loan_schedule_helpers import as_rows, day, load, terms_of

D = Decimal
CAR = terms_of(load("car_loan"))


def test_rate_change_fixture() -> None:
    data = load("rate_change")
    terms = terms_of(data)
    change = RateChange(day("2027-11-01"), D("0.075"))
    assert natural_from(terms, change) == 13  # the first period starting on/after 1 Nov 2027
    schedule = project(terms, [change])
    assert as_rows(schedule.lines) == data["lines"]
    assert [str(p) for p in schedule.payments] == data["expected"]["payments"]
    # as a recalculation of version 1: lines dated before the change are kept
    v1 = generate_schedule(terms)
    kept = [ln for ln in v1.lines if ln.date < change.date]
    assert len(kept) == 11
    recalculated = project(terms, [change], kept=kept)
    assert recalculated.lines[:11] == v1.lines[:11]
    assert all(a is b for a, b in zip(recalculated.lines[:11], kept, strict=True))
    assert as_rows(recalculated.lines) == data["lines"]


def test_early_repayment_fixture() -> None:
    data = load("early_repayment")
    terms = terms_of(data)
    extra = ExtraPayment(day("2027-12-01"), D("5000.00"))
    v1 = generate_schedule(terms)
    kept = [ln for ln in v1.lines if ln.date < extra.date]
    schedule = project(terms, [extra], kept=kept)
    assert as_rows(schedule.lines) == data["lines"]
    assert schedule.count == data["expected"]["count"] == 39  # the term shortens
    assert schedule.payments == (D("585.98"),)  # the regular payment stays
    assert str(schedule.final_payment) == data["expected"]["final_payment"]


def test_recurring_extra_with_an_end() -> None:
    extra = ExtraPayment(
        dt.date(2027, 6, 1), D("100.00"), recurring=True, until=dt.date(2027, 9, 1)
    )
    lines = project(CAR, [extra]).lines
    assert [ln.extra for ln in lines[5:11]] == [D("0.00")] + [D("100.00")] * 4 + [D("0.00")]
    assert {ln.payment for ln in lines[6:10]} == {D("792.88")}
    # 400 paid early: still 60 payments, the last one much smaller
    assert lines[-1].closing == 0 and lines[-1].payment < D("200.00")


def test_extra_larger_than_the_balance_pays_off() -> None:
    lines = project(CAR, [ExtraPayment(dt.date(2027, 1, 1), D("100000.00"))]).lines
    assert len(lines) == 2
    last = lines[-1]
    assert last.payment == last.opening + last.interest and last.closing == 0
    assert last.extra == 0  # capped: the payoff is the whole payment


def test_payment_holiday_capitalises_and_reamortises() -> None:
    holiday = PaymentHoliday(dt.date(2027, 3, 1), payments=2)
    schedule = project(CAR, [holiday])
    skipped = [ln for ln in schedule.lines if ln.status is LineStatus.SKIPPED]
    assert [ln.n for ln in skipped] == [4, 5]
    for line in skipped:
        assert line.payment == 0 and line.principal == -line.interest
        assert line.closing == line.opening + line.interest
        assert not line.negative_amortisation
    assert schedule.count == 60  # the term does not move
    assert schedule.payments[0] == D("692.88") and schedule.payments[1] > D("692.88")
    assert schedule.lines[5].payment == schedule.payments[1]
    assert schedule.lines[-1].closing == 0
    with pytest.raises(ValueError, match="last payment"):
        project(CAR, [PaymentHoliday(dt.date(2031, 10, 1), payments=2)])


def test_restructure_moves_the_term_and_rate() -> None:
    event = Restructure(dt.date(2028, 1, 1), nominal_rate=D("0.0499"), remaining_payments=24)
    schedule = project(CAR, [event])
    assert event.date == schedule.lines[13].due  # from payment 14
    assert schedule.count == 13 + 24
    assert schedule.lines[-1].closing == 0
    assert schedule.lines[13].interest == (schedule.lines[13].opening * D("0.0499") / 12).quantize(
        D("0.01")
    )
    to_io = Restructure(dt.date(2028, 1, 1), payment_type=PaymentType.INTEREST_ONLY)
    lines = project(CAR, [to_io]).lines
    assert {ln.principal for ln in lines[13:-1]} == {D("0.00")}
    custom = Restructure(
        dt.date(2028, 1, 1), payment_type=PaymentType.CUSTOM, payment_amount=D("1000.00")
    )
    assert {ln.payment for ln in project(CAR, [custom]).lines[13:-1]} == {D("1000.00")}
    with pytest.raises(ValueError, match="payment amount"):
        Restructure(dt.date(2028, 1, 1), payment_type=PaymentType.CUSTOM)


def test_rate_change_split_by_days() -> None:
    terms = LoanTerms(
        D("12000.00"),
        D("0.0365"),
        12,
        dt.date(2027, 2, 1),
        disbursement_date=dt.date(2027, 1, 1),
        rate_change_basis=RateChangeBasis.SPLIT_BY_DAYS,
    )
    change = RateChange(dt.date(2027, 3, 11), D("0.073"))
    lines = project(terms, [change]).lines
    plain = project(LoanTerms(D("12000.00"), D("0.0365"), 12, dt.date(2027, 2, 1)), [change]).lines
    # period 3 (1 Mar … 1 Apr) is split: 10 days at 3.65 %, 21 days at 7.3 %
    opening = lines[2].opening
    expected = (opening * (D("0.0365") * 10 + D("0.073") * 21) / 365).quantize(D("0.01"))
    assert lines[2].interest == expected
    assert plain[2].interest == (opening * D("0.0365") / 12).quantize(D("0.01"))  # next period
    assert lines[3].interest == (lines[3].opening * D("0.073") / 12).quantize(D("0.01"))
    assert lines[-1].closing == 0


def test_events_after_the_end_and_fully_posted_are_refused() -> None:
    with pytest.raises(ValueError, match="after the last payment"):
        resolve_from(CAR, ExtraPayment(dt.date(2035, 1, 1), D("1.00")), 0)
    with pytest.raises(ValueError, match="after the last payment period"):
        resolve_from(CAR, RateChange(dt.date(2035, 1, 1), D("0.05")), 0)
    with pytest.raises(ValueError, match="nothing can change"):
        resolve_from(CAR, ExtraPayment(dt.date(2027, 1, 1), D("1.00")), 60)
    # an event dated within the kept (posted) lines applies from the first line after them
    assert resolve_from(CAR, ExtraPayment(dt.date(2027, 1, 1), D("1.00")), 10) == 11
    with pytest.raises(ValueError, match="first lines"):
        project(CAR, [], kept=generate_schedule(CAR).lines[1:3])


def test_replaying_recorded_events_is_stable() -> None:
    """A second recalculation replays the first event at its recorded payment: a recurring extra
    keeps going after a later rate change, and the kept lines include the first event's lines."""
    extra = ExtraPayment(dt.date(2027, 3, 1), D("50.00"), recurring=True, from_n=4)
    v2 = project(CAR, [extra])
    change = RateChange(dt.date(2028, 6, 1), D("0.0599"))
    kept = [ln for ln in v2.lines if ln.date < change.date]
    resolved = RateChange(
        change.date, change.nominal_rate, from_n=resolve_from(CAR, change, len(kept))
    )
    v3 = project(CAR, [extra, resolved], kept=kept)
    assert v3.lines[: len(kept)] == v2.lines[: len(kept)]
    assert all(ln.extra == D("50.00") for ln in v3.lines[len(kept) : -1])
    assert v3.lines[-1].closing == 0


# ---- property: the posted prefix is invariant ----------------------------------------------

events = st.one_of(
    st.builds(
        RateChange,
        date=st.dates(dt.date(2026, 12, 1), dt.date(2031, 6, 1)),
        nominal_rate=st.decimals(min_value=D("0"), max_value=D("0.20"), places=4),
    ),
    st.builds(
        ExtraPayment,
        date=st.dates(dt.date(2026, 12, 1), dt.date(2031, 6, 1)),
        amount=st.decimals(min_value=D("0.01"), max_value=D("50000.00"), places=2),
        recurring=st.booleans(),
    ),
    st.builds(
        PaymentHoliday,
        date=st.dates(dt.date(2026, 12, 1), dt.date(2030, 6, 1)),
        payments=st.integers(min_value=1, max_value=3),
    ),
    st.builds(
        Restructure,
        date=st.dates(dt.date(2026, 12, 1), dt.date(2031, 6, 1)),
        nominal_rate=st.none() | st.decimals(min_value=D("0"), max_value=D("0.20"), places=4),
        remaining_payments=st.none() | st.integers(min_value=1, max_value=120),
    ),
)


@settings(max_examples=400, deadline=None)
@given(
    principal=st.decimals(min_value=D("1000.00"), max_value=D("900000.00"), places=2),
    rate=st.decimals(min_value=D("0"), max_value=D("0.20"), places=4),
    payments=st.integers(min_value=2, max_value=120),
    payment_type=st.sampled_from(
        [PaymentType.BLENDED, PaymentType.FIXED_PRINCIPAL, PaymentType.INTEREST_ONLY]
    ),
    frequency=st.sampled_from([PaymentFrequency.MONTHLY, PaymentFrequency.BI_WEEKLY]),
    posted_share=st.floats(min_value=0, max_value=1),
    event=events,
)
def test_posted_prefix_invariant(
    principal: Decimal,
    rate: Decimal,
    payments: int,
    payment_type: PaymentType,
    frequency: PaymentFrequency,
    posted_share: float,
    event: Event,
) -> None:
    terms = LoanTerms(
        principal,
        rate,
        payments,
        dt.date(2027, 1, 1),
        Compounding.MONTHLY,
        frequency,
        payment_type,
        disbursement_date=dt.date(2026, 12, 1),
    )
    try:
        v1 = generate_schedule(terms)
    except ValueError:
        return  # a payment that doesn't cover the interest is refused, not scheduled
    posted = int(posted_share * (v1.count - 1))
    # kept = the posted lines plus the lines dated before the event
    kept = max(posted, sum(1 for ln in v1.lines if ln.date < event.date))
    try:
        start = resolve_from(terms, event, kept)
        v2 = project(terms, [_at(event, start)], kept=v1.lines[:kept])
    except ValueError as refused:
        assert any(
            word in str(refused)
            for word in ("after the last payment", "nothing can change", "last payment")
        )
        return
    assert start > posted
    # the kept prefix is the same objects, byte for byte
    assert v2.lines[:kept] == v1.lines[:kept]
    assert all(a is b for a, b in zip(v2.lines[:kept], v1.lines[:kept], strict=True))
    # the regenerated lines continue from the last kept closing balance, identities hold
    previous = v1.lines[kept - 1].closing if kept else principal
    for line in v2.lines[kept:]:
        assert line.opening == previous
        assert line.closing == line.opening - line.principal
        assert line.payment == line.interest + line.principal
        assert line.payment >= 0 and line.interest >= 0
        previous = line.closing
    assert v2.lines[-1].closing == 0
    if isinstance(event, ExtraPayment) and payment_type is PaymentType.BLENDED:
        assert v2.payments == v1.payments  # an extra payment never changes the regular payment


def _at(event: Event, start: int) -> Event:
    from dataclasses import replace

    return replace(event, from_n=start)
