"""I-02-T09: the monthly depreciation auto-run — off by default, one run per organisation and
period however many dispatches, deliveries or restarts."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.assets.jobs import asset_settings, auto_run, dispatch, due_period
from numo9.assets.models import DepreciationRun, RunStatus
from numo9.assets.runs import post_run
from numo9.assets.tasks import depreciation_auto_run_job
from numo9.jobs.models import JobRun, JobStatus
from numo9.ledger.models import JournalEntry
from numo9.tenancy.context import org_context

from .asset_helpers import org_with_chart
from .depreciation_helpers import lock, registered_asset
from .job_helpers import deliver

pytestmark = pytest.mark.django_db
D = Decimal
#: 2 Dec 2026, 15:00 UTC — 10:00 in Toronto: the period due is 30 Nov 2026.
NOW = dt.datetime(2026, 12, 2, 15, 0, tzinfo=dt.UTC)
NOV = dt.date(2026, 11, 30)


@pytest.fixture
def org() -> Any:
    found = org_with_chart()
    registered_asset(found)
    return found


def turn_on(org: Any) -> None:
    settings = asset_settings(org)
    with org_context(org):
        settings.auto_run_depreciation = True
        settings.save()


def runs(org: Any) -> list[Any]:
    with org_context(org):
        return list(DepreciationRun.objects.filter(status=RunStatus.POSTED))


def test_off_by_default_nothing_is_started(org: Any, sent: list[dict[str, Any]]) -> None:
    assert asset_settings(org).auto_run_depreciation is False
    assert dispatch(NOW) == {"started": 0, "duplicate": 0, "covered": 0}
    assert sent == []


def test_dispatch_starts_one_job_per_organisation_and_period(
    org: Any, sent: list[dict[str, Any]]
) -> None:
    turn_on(org)
    assert due_period(org, NOW) == NOV
    assert dispatch(NOW)["started"] == 1
    assert dispatch(NOW)["duplicate"] == 1  # the next tick: same key, nothing sent
    assert len(sent) == 1
    job = JobRun.platform_runs.get(task_name="numo9.assets.depreciation_auto_run")
    assert job.idempotency_key == f"numo9.assets.depreciation_auto_run:{org.public_id}:2026-11-30"
    result = deliver(depreciation_auto_run_job, sent[0])
    assert result["status"] == "posted" and result["total"] == "595.24"
    # Redelivered after it finished (a worker restarted before acknowledging): stored result,
    # nothing posted again.
    again = deliver(depreciation_auto_run_job, sent[0])
    assert again == result
    job.refresh_from_db()
    assert job.status == JobStatus.SUCCEEDED
    assert [r.period_end for r in runs(org)] == [NOV]
    assert runs(org)[0].source == "scheduler"
    with org_context(org):
        assert JournalEntry.objects.filter(journal_type="depreciation").count() == 1
    # Covered from now on: not started again.
    assert dispatch(NOW)["covered"] == 1


def test_a_person_posting_first_leaves_the_job_nothing_to_do(org: Any) -> None:
    turn_on(org)
    first = post_run(org, NOV, today=dt.date(2026, 12, 2))
    result = auto_run(org, NOV)
    assert result["status"] == "already_posted" and result["run"] == str(first.run.public_id)
    assert len(runs(org)) == 1


def test_a_refused_period_is_recorded_not_raised(org: Any) -> None:
    lock(org, NOV)
    result = auto_run(org, NOV)
    assert result["status"] == "refused" and result["code"] == "assets.depreciation.locked"
    assert result["message"].startswith("GL locked to 30 Nov 2026")
    assert runs(org) == []


def test_each_organisation_on_its_own_date(org: Any) -> None:
    from numo9.orgsettings.service import get_settings

    early = dt.datetime(2026, 12, 1, 3, 0, tzinfo=dt.UTC)  # still 30 Nov in Toronto
    assert due_period(org, early) == dt.date(2026, 10, 31)
    tokyo = org_with_chart("Tokyo Branch Ltd.")
    settings = get_settings(tokyo)
    settings.time_zone = "Asia/Tokyo"
    settings.save()
    tokyo.refresh_from_db()
    assert due_period(tokyo, early) == NOV
