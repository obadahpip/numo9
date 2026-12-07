"""O-04-T09 — event subscriptions: a source change enqueues one debounced regeneration of the
organisation's calendar. Acceptance: a G-03a cycle switch is reflected after one job cycle (the
queued job runs → the calendar shows the new periods). Also: G-03b stop, N-07 schedule change, G-08
instalment change, O-02 due change and G-09 paid enqueue; a burst gives one job per 30-second
window; G-09 paid marks the deadline paid at once."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.accounts.models import User
from numo9.deadlines import events
from numo9.deadlines.engine import regenerate
from numo9.deadlines.models import Deadline
from numo9.deadlines.tasks import JOB, regenerate_job
from numo9.tax.filing_service import switch_frequency
from numo9.tax.stop_restart import stop
from numo9.tenancy.context import org_context
from tests.deadline_helpers import seeded  # noqa: F401 - fixture
from tests.filing_helpers import registration
from tests.job_helpers import deliver
from tests.remittance_helpers import profile

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("seeded")]

day = dt.date
TODAY = day(2026, 6, 15)


def _jobs(sent: list[dict[str, Any]], org: Any) -> list[dict[str, Any]]:
    return [m for m in sent if m["task"] == JOB and m["kwargs"]["org_id"] == str(org.public_id)]


def _returns(org: Any) -> list[tuple[dt.date, dt.date]]:
    with org_context(org):
        return sorted(
            Deadline.objects.filter(type="gst_hst_return").values_list("period_start", "period_end")
        )


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The debounce clock: advance ``clock[0]`` by DEBOUNCE_SECONDS to open a new window."""
    now = [1_000_000.0]
    monkeypatch.setattr("numo9.deadlines.events.time.time", lambda: now[0])
    return now


def test_cycle_switch_reflected_within_one_job_cycle(
    sent: list[dict[str, Any]], clock: list[float]
) -> None:
    reg = registration("Switch Ltd.")
    org = reg.organisation
    with org_context(org):
        switch_frequency(reg, "quarterly", day(2026, 1, 1), today=TODAY)
    regenerate(org, today=TODAY)
    assert (day(2026, 7, 1), day(2026, 9, 30)) in _returns(org)
    sent.clear()
    clock[0] += events.DEBOUNCE_SECONDS  # a new window: the switch's own job
    with org_context(org):
        switch_frequency(reg, "monthly", day(2026, 7, 1), approval_ref="CRA-9", today=TODAY)
    [message] = _jobs(sent, org)  # the cycle and its periods: one debounced job
    assert message["countdown"] == events.DEBOUNCE_SECONDS
    result = deliver(regenerate_job, message)  # the job cycle
    assert result["changes"] > 0
    returns = _returns(org)
    assert (day(2026, 7, 1), day(2026, 7, 31)) in returns
    assert (day(2026, 8, 1), day(2026, 8, 31)) in returns
    assert (day(2026, 7, 1), day(2026, 9, 30)) not in returns


def test_burst_is_one_job_per_window(sent: list[dict[str, Any]], clock: list[float]) -> None:
    reg = registration("Burst Ltd.")
    org = reg.organisation
    clock[0] += events.DEBOUNCE_SECONDS
    sent.clear()
    for _ in range(5):
        events.enqueue(org, "test")
    assert len(_jobs(sent, org)) == 1
    clock[0] += events.DEBOUNCE_SECONDS
    events.enqueue(org, "test")
    assert len(_jobs(sent, org)) == 2


def test_every_source_enqueues(sent: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch) -> None:
    from numo9.practice import catalogue
    from numo9.practice.engagements import LineInput, create_engagement
    from numo9.remittances.profiles import change_remitter_type
    from tests.practice_helpers import EngagementWorld
    from tests.taxpayment_helpers import confirmed_computation

    reasons: list[str] = []
    real = events.enqueue

    def spy(organisation: Any, reason: str = "") -> Any:
        reasons.append(reason)
        return real(organisation, reason)

    monkeypatch.setattr(events, "enqueue", spy)
    reg = registration("Sources Ltd.")
    org = reg.organisation
    dana = User.objects.create_user("dana@sources.ca", name="Dana Lee")
    with org_context(org):
        switch_frequency(reg, "quarterly", day(2026, 1, 1), today=TODAY)
        stop(reg, day(2026, 9, 30), "small_supplier", user=dana, today=TODAY)
    assert {"filing_cycle", "stop_restart"} <= set(reasons)
    profile(org, "regular")
    change_remitter_type(org, remitter_type="accelerated_2", effective_from=day(2027, 1, 1))
    assert reasons.count("remitter_profile") >= 2
    confirmed_computation(org)
    assert "corporate" in reasons
    monkeypatch.setattr(catalogue, "today", lambda: day(2026, 6, 1))
    w = EngagementWorld()
    reasons.clear()
    create_engagement(w.firm, w.maple, user=w.sam, lines=[LineInput(w.year_end)])
    assert "engagement" in reasons


def test_g09_paid_marks_the_deadline_paid_and_regenerates(
    sent: list[dict[str, Any]], clock: list[float]
) -> None:
    from numo9.taxpayments.downstream import PAID_HOOKS, deadline_key
    from numo9.taxpayments.models import TaxObligation

    reg = registration("Paid Ltd.")
    org = reg.organisation
    with org_context(org):
        switch_frequency(reg, "quarterly", day(2026, 1, 1), today=TODAY)
    regenerate(org, today=TODAY)
    with org_context(org):
        obligation = TaxObligation.objects.create(
            organisation=org,
            kind="gst_hst",
            agency="cra",
            registration=reg,
            label="GST/HST Q1",
            period_start=day(2026, 1, 1),
            period_end=day(2026, 3, 31),
            due_date=day(2026, 4, 30),
            amount_due=Decimal("100.00"),
            source_type="tax.filingperiod",
            natural_key="gst_hst:test",
        )
    sent.clear()
    clock[0] += events.DEBOUNCE_SECONDS
    payload = {"deadline": {"natural_key": deadline_key(obligation), "status": "paid"}}
    assert events.on_obligation_paid in PAID_HOOKS
    for hook in list(PAID_HOOKS):
        hook(obligation, payload)
    with org_context(org):
        row = Deadline.objects.get(natural_key=deadline_key(obligation))
    assert (row.type, row.status, row.paid_at is not None) == ("gst_hst_payment", "paid", True)
    assert _jobs(sent, org)
    # an instalment's key carries its suffix, as the calendar's
    obligation.details = {"instalment": 2}
    assert deadline_key(obligation).endswith(":2026-01-01:i2")
