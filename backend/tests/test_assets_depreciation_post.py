"""I-02-T06: posting a run — one balanced depreciation journal in the accounting book, once."""

from __future__ import annotations

import datetime as dt
import threading
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection

from numo9.assets.models import DepreciationLine, DepreciationRun, RunStatus
from numo9.assets.runs import DepreciationRefused, post_run, preview
from numo9.ledger.models import JournalEntry
from numo9.tenancy.context import org_context

from .asset_helpers import default_type, org_with_chart
from .depreciation_helpers import db_asset, registered_asset

D = Decimal
NOV = dt.date(2026, 11, 30)
TODAY = dt.date(2026, 12, 2)


def books(org: Any) -> list[Any]:
    desk = registered_asset(org)
    chair = registered_asset(org, name="Chairs", cost=D("2400.00"), useful_life_months=24)
    van = db_asset(org, default_type(org, "vehicles"), in_service_date=dt.date(2026, 8, 1))
    return [desk, chair, van]


@pytest.mark.django_db
def test_post_writes_one_balanced_accounting_book_journal_per_type() -> None:
    from numo9.audit.models import AuditEvent

    org = org_with_chart()
    books(org)
    expected = preview(org, NOV, today=TODAY)
    result = post_run(org, NOV, today=TODAY)
    assert result.created
    run = result.run
    with org_context(org):
        entry = JournalEntry.objects.get(pk=run.journal_id)
        lines = list(entry.lines.select_related("account").order_by("line_no"))
        stored = list(DepreciationLine.objects.filter(run=run))
        events = AuditEvent.objects.filter(
            action="assets.depreciation_run.posted", object_id=str(run.public_id)
        )
        assert events.count() == 1
    assert run.status == RunStatus.POSTED and run.total == expected.total == D("1761.91")
    assert run.asset_count == 3 and run.period_start == dt.date(2026, 7, 1)
    assert entry.journal_type == "depreciation" and entry.date == NOV
    assert entry.source_type == "assets.depreciation_run"
    assert entry.source_id == str(run.public_id)
    assert {line.book for line in lines} == {"accounting"}
    assert sum(line.debit for line in lines) == sum(line.credit for line in lines) == run.total
    pairs = [(line.account.code, line.debit, line.credit) for line in lines]
    # Furniture: desk 595.24 + chairs 5 × 100.00; vehicles: van 666.67.
    assert pairs == [
        ("6500", D("1095.24"), D("0.00")),
        ("1621", D("0.00"), D("1095.24")),
        ("6500", D("666.67"), D("0.00")),
        ("1641", D("0.00"), D("666.67")),
    ]
    assert "Furniture and fixtures" in lines[0].description
    # The run's lines are the preview's lines.
    assert sorted((s.asset_id, s.amount) for s in stored) == sorted(
        (line.asset_id, line.amount) for line in expected.lines
    )
    assert run.idempotency_key == f"depreciation:{org.public_id}:2026-11-30"


@pytest.mark.django_db
def test_second_post_of_the_period_is_refused_or_returned() -> None:
    org = org_with_chart()
    books(org)
    first = post_run(org, NOV, today=TODAY)
    with pytest.raises(DepreciationRefused) as again:
        post_run(org, NOV, today=TODAY)
    assert again.value.code == "assets.depreciation.already_run"
    returned = post_run(org, NOV, today=TODAY, if_posted="return")
    assert not returned.created and returned.run.pk == first.run.pk
    with org_context(org):
        assert JournalEntry.objects.filter(journal_type="depreciation").count() == 1
    # The next month continues from the posted run.
    december = post_run(org, dt.date(2026, 12, 31), today=TODAY)
    assert december.run.total == D("119.05") + D("100.00") + D("166.66")


@pytest.mark.django_db
def test_nothing_to_post_leaves_nothing_behind() -> None:
    org = org_with_chart()
    with pytest.raises(DepreciationRefused) as empty:
        post_run(org, NOV, today=TODAY)
    assert empty.value.code == "assets.depreciation.nothing_to_post"
    with org_context(org):
        assert not DepreciationRun.objects.exists()
        assert not JournalEntry.objects.filter(journal_type="depreciation").exists()


@pytest.mark.django_db(transaction=True)
def test_two_concurrent_posts_one_succeeds_one_conflicts() -> None:
    org = org_with_chart()
    books(org)
    outcomes: list[str] = []
    barrier = threading.Barrier(2)

    def attempt() -> None:
        try:
            barrier.wait()
            post_run(org, NOV, today=TODAY)
            outcomes.append("posted")
        except DepreciationRefused as refused:
            outcomes.append(str(refused.code))
        finally:
            connection.close()

    threads = [threading.Thread(target=attempt) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(outcomes) == ["assets.depreciation.already_run", "posted"]
    with org_context(org):
        assert DepreciationRun.objects.filter(status=RunStatus.POSTED).count() == 1
        assert JournalEntry.objects.filter(journal_type="depreciation").count() == 1
