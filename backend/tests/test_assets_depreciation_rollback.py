"""I-02-T08: rollback — latest run only, open period, reason required, by JE reverse()."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.assets.models import RunStatus
from numo9.assets.runs import DepreciationRefused, post_run, preview, rollback_run
from numo9.ledger.balances import balances
from numo9.ledger.models import JournalEntry, JournalStatus
from numo9.tenancy.context import org_context

from .asset_helpers import account, org_with_chart
from .depreciation_helpers import lock, registered_asset

pytestmark = pytest.mark.django_db
D = Decimal
OCT, NOV = dt.date(2026, 10, 31), dt.date(2026, 11, 30)
TODAY = dt.date(2026, 12, 2)
REASON = "Wrong useful life on the reception desk"


@pytest.fixture
def org() -> Any:
    found = org_with_chart()
    registered_asset(found)
    return found


def accumulated(org: Any, as_of: dt.date = NOV) -> Decimal:
    accum = account(org, "1621")
    with org_context(org):
        found = balances("accounting", as_of=as_of, accounts=[accum.pk], organisation=org)
    return -found.get(accum.pk, D("0.00"))


def test_rollback_restores_book_values_and_records_the_reason(
    org: Any, django_user_model: Any
) -> None:
    from numo9.audit.models import AuditEvent

    person = django_user_model.objects.create_user(email="ana@example.com", password="x" * 12)
    post_run(org, OCT, today=TODAY)
    before = preview(org, NOV, today=TODAY)
    posted = post_run(org, NOV, today=TODAY).run
    assert accumulated(org) == D("595.24")
    rolled = rollback_run(posted, reason=f"  {REASON}  ", user=person)
    assert rolled.status == RunStatus.ROLLED_BACK and rolled.rollback_reason == REASON
    assert rolled.rolled_back_by == person and rolled.rolled_back_at is not None
    with org_context(org):
        original = JournalEntry.objects.get(pk=posted.journal_id)
        reversal = JournalEntry.objects.get(pk=rolled.reversal_journal_id)
        event = AuditEvent.objects.get(
            action="assets.depreciation_run.rolled_back", object_id=str(posted.public_id)
        )
    assert original.status == JournalStatus.REVERSED
    assert reversal.reversal_of_id == original.pk and reversal.date == NOV
    assert reversal.journal_type == "depreciation"
    assert event.meta["reason"] == REASON and event.actor_user_id == person.pk
    # Back to the October book values: the GL and the next preview.
    assert accumulated(org) == D("476.19")
    after = preview(org, NOV, today=TODAY)
    assert [(r.asset_id, r.opening_accumulated, r.amount) for r in after.lines] == [
        (r.asset_id, r.opening_accumulated, r.amount) for r in before.lines
    ]
    # The period can be run again.
    again = post_run(org, NOV, today=TODAY)
    assert again.created and again.run.total == posted.total


def test_only_the_latest_posted_run_with_a_reason(org: Any) -> None:
    october = post_run(org, OCT, today=TODAY).run
    november = post_run(org, NOV, today=TODAY).run
    with pytest.raises(DepreciationRefused) as earlier:
        rollback_run(october, reason=REASON)
    assert earlier.value.code == "assets.depreciation.not_latest"
    assert "30 Nov 2026" in earlier.value.messages[0]
    with pytest.raises(DepreciationRefused) as short:
        rollback_run(november, reason="oops")
    assert short.value.code == "assets.depreciation.reason_required"
    rollback_run(november, reason=REASON)
    with pytest.raises(DepreciationRefused) as twice:
        rollback_run(november, reason=REASON)
    assert twice.value.code == "assets.depreciation.not_posted"
    rollback_run(october, reason=REASON)  # now the latest
    assert accumulated(org) == D("0.00")


def test_rollback_refused_in_a_locked_period(org: Any) -> None:
    november = post_run(org, NOV, today=TODAY).run
    lock(org, NOV)
    with pytest.raises(DepreciationRefused) as refused:
        rollback_run(november, reason=REASON)
    assert refused.value.code == "assets.depreciation.locked"
    assert refused.value.messages[0].startswith("GL locked to 30 Nov 2026")
    november.refresh_from_db()
    assert november.status == RunStatus.POSTED
