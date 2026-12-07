"""O-04-T08 — the upsert engine. Acceptance: regenerating twice gives 0 changes; obsolete derived
entries are removed only for unfiled periods — filed history is preserved; custom entries are
never touched. Property test (Hypothesis): random sequences of frequency switches and filings,
each followed by a regeneration, never duplicate a deadline, keep every filed one, leave no
deadline of a removed unfiled period, and a second regeneration changes nothing."""

from __future__ import annotations

import contextlib
import datetime as dt
import os
from typing import Any

import pytest
from django.utils import timezone
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.deadlines.custom import add_custom
from numo9.deadlines.engine import regenerate
from numo9.deadlines.models import Deadline
from numo9.tax.filing_service import switch_frequency
from numo9.tax.models import FilingCycle, FilingPeriod, PeriodStatus, TaxError
from numo9.tenancy.context import org_context
from tests.deadline_helpers import seeded  # noqa: F401 - fixture
from tests.filing_helpers import registration
from tests.remittance_helpers import profile

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("seeded")]

day = dt.date
TODAY = day(2026, 6, 15)
NOW = dt.datetime(2026, 6, 15, 16, 0, tzinfo=dt.UTC)
START, STOP = day(2026, 1, 1), day(2027, 12, 31)
EXAMPLES = int(os.environ.get("NUMO9_DEADLINE_PROPERTY_EXAMPLES", "25"))


def _regen(org: Any, **kw: Any) -> dict[str, int]:
    return regenerate(org, now=NOW, today=TODAY, **kw)


def _rows(org: Any) -> list[Deadline]:
    with org_context(org):
        return list(Deadline.objects.filter(deleted_at__isnull=True).order_by("due_date", "pk"))


def _file(reg: Any, end: dt.date) -> None:
    """Mark the period ending ``end`` filed, and its return deadline (as a mark-filed does)."""
    with org_context(reg.organisation):
        period = FilingPeriod.objects.get(registration=reg, end=end)
        period.status = PeriodStatus.FILED
        period.save(update_fields=["status"])
        Deadline.objects.filter(source_ref=str(period.public_id), type="gst_hst_return").update(
            status="filed", filed_at=timezone.now()
        )


def test_regenerating_twice_changes_nothing() -> None:
    reg = registration("Twice Ltd.")
    org = reg.organisation
    with org_context(org):
        switch_frequency(reg, "quarterly", START, today=TODAY)
    profile(org, "accelerated_2")
    first = _regen(org)
    assert first["created"] > 0 and first["updated"] == first["deleted"] == 0
    second = _regen(org)
    assert second["changes"] == 0
    assert second["unchanged"] == first["created"]
    keys = [r.natural_key for r in _rows(org)]
    assert len(keys) == len(set(keys))


def test_switch_updates_by_key_and_removes_only_unfiled() -> None:
    reg = registration("Switch Ltd.")
    org = reg.organisation
    with org_context(org):
        switch_frequency(reg, "monthly", START, today=TODAY)
    _regen(org)
    _file(reg, day(2026, 1, 31))
    filed_before = [(r.pk, r.due_date, r.status) for r in _rows(org) if r.status == "filed"]
    assert len(filed_before) == 1
    custom = add_custom(org, title="Call Ana", due_date=day(2026, 9, 1))
    with org_context(org):
        switch_frequency(reg, "quarterly", day(2026, 7, 1), approval_ref="CRA-1", today=TODAY)
    counts = _regen(org)
    assert counts["deleted"] > 0  # August, September… (unfiled months) left
    assert counts["updated"] > 0  # July → the Jul–Sep quarter: same key, new end and due date
    rows = _rows(org)
    assert [(r.pk, r.due_date, r.status) for r in rows if r.status == "filed"] == filed_before
    returns = sorted((r.period_start, r.period_end) for r in rows if r.type == "gst_hst_return")
    assert (day(2026, 7, 1), day(2026, 9, 30)) in returns
    assert (day(2026, 8, 1), day(2026, 8, 31)) not in returns
    july = [r for r in rows if r.type == "gst_hst_return" and r.period_start == day(2026, 7, 1)]
    assert len(july) == 1 and july[0].due_date == day(2026, 11, 2)
    assert custom.pk in {r.pk for r in rows}  # custom entries are never touched
    assert _regen(org)["changes"] == 0


def test_filed_deadline_is_kept_when_its_source_is_gone() -> None:
    reg = registration("History Ltd.")
    org = reg.organisation
    with org_context(org):
        switch_frequency(reg, "quarterly", START, today=TODAY)
    _regen(org)
    with org_context(org):
        row = Deadline.objects.get(type="gst_hst_payment", period_start=START)
        row.status = "paid"
        row.save()
        FilingPeriod.objects.filter(registration=reg).delete()  # the source disappears
    counts = _regen(org)
    assert counts["kept"] == 1
    sales = [(r.type, r.status) for r in _rows(org) if r.type.startswith("gst")]
    assert sales == [("gst_hst_payment", "paid")]


def test_only_regenerates_the_named_generators() -> None:
    reg = registration("Only Ltd.")
    org = reg.organisation
    with org_context(org):
        switch_frequency(reg, "quarterly", START, today=TODAY)
    profile(org, "regular")
    _regen(org)
    with org_context(org):
        FilingPeriod.objects.filter(registration=reg).delete()
    counts = _regen(org, only=["payroll"])
    assert counts["deleted"] == 0  # the sales-tax rows are not payroll's
    assert any(r.type == "gst_hst_return" for r in _rows(org))
    assert _regen(org, only=["sales_tax"])["deleted"] > 0


# ---- property test ---------------------------------------------------------------------------

frequencies = st.sampled_from(["monthly", "quarterly", "annual"])
switch_dates = st.one_of(
    st.dates(min_value=START, max_value=STOP).map(lambda d: d.replace(day=1)),
    st.just(day(2027, 1, 1)),
)
operations = st.lists(
    st.one_of(
        st.tuples(st.just("switch"), frequencies, switch_dates),
        st.tuples(st.just("file"), st.integers(1, 3), st.none()),
    ),
    min_size=1,
    max_size=6,
)


@pytest.fixture
def reg(db: None) -> Any:
    return registration("Property Ltd.", start=START, stop=STOP)


@settings(
    max_examples=EXAMPLES,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(first=frequencies, ops=operations)
def test_random_switch_sequences(reg: Any, first: str, ops: list[tuple[Any, ...]]) -> None:
    org = reg.organisation
    with org_context(org):
        Deadline.objects.all().delete()
        FilingPeriod.objects.filter(registration=reg).delete()
        FilingCycle.objects.filter(registration=reg).delete()
        switch_frequency(reg, first, START, today=TODAY)
    _regen(org)
    for kind, a, b in ops:
        with org_context(org):
            if kind == "switch":
                with contextlib.suppress(TaxError):  # refused (inside a filed period…)
                    switch_frequency(reg, a, b, approval_ref="CRA-1", today=TODAY)
            else:
                unfiled = FilingPeriod.objects.filter(registration=reg).exclude(
                    status__in=(PeriodStatus.FILED, PeriodStatus.PAID)
                )
                ends = [p.end for p in unfiled.order_by("start")[:a]]
        if kind == "file":
            for end in ends:
                _file(reg, end)
        filed = {(r.pk, r.natural_key, r.due_date) for r in _rows(org) if r.status == "filed"}
        _regen(org)
        assert _regen(org)["changes"] == 0, "a second regeneration changed something"
        rows = _rows(org)
        keys = [r.natural_key for r in rows]
        assert len(keys) == len(set(keys)), "duplicate deadline"
        assert filed <= {(r.pk, r.natural_key, r.due_date) for r in rows if r.status == "filed"}
        with org_context(org):
            periods = {str(p.public_id) for p in FilingPeriod.objects.filter(registration=reg)}
        for row in rows:
            if row.status != "filed" and row.type == "gst_hst_return":
                assert row.source_ref in periods, "deadline of a removed unfiled period"
        assert {r.source_ref for r in rows if r.type == "gst_hst_return"} >= periods
