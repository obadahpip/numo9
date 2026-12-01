"""H-05-T09 — back-dated receipt recalculation (ADR-0011 §4–5).

Back-dated receipt fixture (moving average): 1 Nov 10 @ 5.00, issues 4 on 5 Nov and 4 on 10 Nov
(20.00 each), then a receipt of 10 @ 8.00 dated 3 Nov: the average from 3 Nov is 6.50, so each
issue costs 26.00 — a correction of 6.00 each on its own date, COGS 52.00, 12 left at 78.00.
FIFO: a receipt dated before the first one is consumed first. A locked issue's correction posts
on the first open date. The replay is idempotent; a long history goes to the job; 300 issues
after a back-dated receipt are all corrected inline."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory import recalc
from numo9.inventory.costing import FixedCostStub, using_costing_service
from numo9.inventory.models import ItemCost, StockMovement
from numo9.orgsettings.models import LockDate
from numo9.tenancy.context import org_context
from tests.costing_helpers import D, corrections, effective, move, tied, use_method
from tests.inventory_books import balance, stock_books

pytestmark = pytest.mark.django_db
NOV = {d: dt.date(2026, 11, d) for d in range(1, 31)}


@pytest.fixture
def books() -> dict[str, Any]:
    return stock_books()


def history(books: dict[str, Any]) -> tuple[StockMovement, StockMovement]:
    move(books, "10", "5.00", day=NOV[1])
    first = move(books, "-4", day=NOV[5])
    second = move(books, "-4", day=NOV[10])
    assert (first.total_cost, second.total_cost) == (D("-20.00"), D("-20.00"))
    return first, second


def test_back_dated_receipt_fixture_yields_known_cogs(books: dict[str, Any]) -> None:
    first, second = history(books)
    move(books, "10", "8.00", day=NOV[3])
    assert (effective(first), effective(second)) == (D("-26.00"), D("-26.00"))
    with org_context(books["org"]):
        fixes = list(StockMovement.objects.filter(cost_basis="correction").order_by("date"))
        assert [(m.date, m.total_cost, m.adjusts_id) for m in fixes] == [
            (NOV[5], D("-6.00"), first.pk),
            (NOV[10], D("-6.00"), second.pk),
        ]
        assert all(m.journal_entry_id for m in fixes)
        state = ItemCost.objects.get(item=books["chair"])
    assert balance(books["cogs"]) == D("52.00")
    assert (state.quantity, state.value, state.avg_cost) == (D("12"), D("78.00"), D("6.500000"))
    assert tied(books)
    # Deterministic and idempotent: replaying again finds nothing to correct.
    with org_context(books["org"]):
        assert recalc.recalculate(books["org"], books["chair"].pk, NOV[1]) == []


def test_fifo_back_dated_receipt_is_consumed_first(books: dict[str, Any]) -> None:
    use_method(books, "fifo")
    move(books, "10", "5.00", day=NOV[2])
    issue = move(books, "-4", day=NOV[5])
    move(books, "10", "8.00", day=NOV[1])  # older layer: the 5 Nov issue takes it first
    assert corrections(books, issue) == [D("-12.00")] and effective(issue) == D("-32.00")
    assert tied(books)


def test_locked_issue_corrected_on_the_first_open_date(books: dict[str, Any]) -> None:
    first, second = history(books)
    with using_costing_service(FixedCostStub()):  # no recalculation while recording
        move(books, "10", "8.00", day=NOV[3])
    with org_context(books["org"]):
        LockDate(organisation=books["org"], module="gl", level="everyone", date=NOV[6]).save()
        made = recalc.recalculate(books["org"], books["chair"].pk, NOV[3])
    assert [(m.date, m.total_cost, m.adjusts_id) for m in made] == [
        (NOV[7], D("-6.00"), first.pk),  # 5 Nov is locked: first open date
        (NOV[10], D("-6.00"), second.pk),
    ]
    assert "locked" in made[0].description
    assert tied(books)


def test_first_open_date_skips_locks(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        assert recalc.first_open_date(books["org"], NOV[5]) == NOV[5]
        LockDate(organisation=books["org"], module="gl", level="everyone", date=NOV[9]).save()
        assert recalc.first_open_date(books["org"], NOV[5]) == NOV[10]


def test_long_history_goes_to_the_job(
    books: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    started: list[dict[str, Any]] = []
    monkeypatch.setattr(recalc, "RECALC_INLINE_LIMIT", 1)
    monkeypatch.setattr(recalc, "start_job", lambda task, **kw: started.append(kw))
    first, _second = history(books)
    move(books, "10", "8.00", day=NOV[3])
    assert corrections(books) == []  # not inline
    assert started and started[0]["items"] == {str(books["chair"].pk): "2026-11-03"}
    assert recalc.recalculate_costs.name == recalc.JOB
    with org_context(books["org"]):
        recalc.recalculate(books["org"], books["chair"].pk, NOV[3])
    assert effective(first) == D("-26.00") and tied(books)


def test_back_dated_receipt_before_300_issues(books: dict[str, Any]) -> None:
    move(books, "300", "5.00", day=NOV[1])
    for _ in range(300):
        move(books, "-1", day=NOV[20])
    move(books, "300", "7.00", day=NOV[2])  # average 6.00 from 2 Nov
    with org_context(books["org"]):
        fixes = StockMovement.objects.filter(cost_basis="correction")
        assert fixes.count() == 300
        assert sum((m.total_cost for m in fixes), Decimal(0)) == D("-300.00")
    assert balance(books["cogs"]) == D("1800.00")
    assert tied(books)
