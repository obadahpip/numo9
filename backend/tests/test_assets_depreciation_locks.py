"""I-02-T07: a run can't post into a locked GL period — the message names the lock."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from numo9.assets.models import DepreciationRun
from numo9.assets.runs import DepreciationRefused, post_run, preview
from numo9.ledger.models import JournalEntry
from numo9.orgsettings.models import LockDate
from numo9.tenancy.context import org_context

from .asset_helpers import org_with_chart
from .depreciation_helpers import lock, registered_asset

pytestmark = pytest.mark.django_db
TODAY = dt.date(2026, 12, 2)
JUNE = dt.date(2026, 6, 30)


@pytest.fixture
def org() -> Any:
    found = org_with_chart()
    registered_asset(found, in_service_date=dt.date(2026, 1, 1), purchase_date=dt.date(2026, 1, 1))
    return found


def test_period_on_or_before_the_gl_lock_is_refused_naming_the_lock(org: Any) -> None:
    lock(org, JUNE)
    for period_end in (dt.date(2026, 5, 31), JUNE):
        with pytest.raises(DepreciationRefused) as refused:
            post_run(org, period_end, today=TODAY)
        assert refused.value.code == "assets.depreciation.locked"
        assert refused.value.messages[0].startswith("GL locked to 30 Jun 2026")
    with pytest.raises(DepreciationRefused) as in_preview:
        preview(org, JUNE, today=TODAY)
    assert "GL locked to 30 Jun 2026" in in_preview.value.messages[0]
    with org_context(org):
        assert not DepreciationRun.objects.exists()
    # After the lock: posts.
    assert post_run(org, dt.date(2026, 7, 31), today=TODAY).created


def test_advisers_only_lock_stops_a_scheduled_run_and_ar_lock_does_not(org: Any) -> None:
    lock(org, dt.date(2026, 9, 30), module="ar")  # another module's lock doesn't matter
    lock(org, JUNE, level="advisers_only")
    with pytest.raises(DepreciationRefused) as refused:
        post_run(org, JUNE, today=TODAY)  # no user: stopped like everyone
    assert "GL locked to 30 Jun 2026" in refused.value.messages[0]
    assert post_run(org, dt.date(2026, 7, 31), today=TODAY).created


def test_lock_set_between_the_check_and_the_posting_is_caught(
    org: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from numo9.assets import runs

    monkeypatch.setattr(runs, "lock_refusal", lambda *args, **kwargs: None)
    lock(org, JUNE)
    with pytest.raises(DepreciationRefused) as refused:
        post_run(org, JUNE, today=TODAY)
    assert refused.value.code == "assets.depreciation.locked"
    assert "2026-06-30" in refused.value.messages[0]  # the posting service's own message
    with org_context(org):
        assert not DepreciationRun.objects.exists()
        assert not JournalEntry.objects.filter(journal_type="depreciation").exists()
        assert LockDate.objects.count() == 1
