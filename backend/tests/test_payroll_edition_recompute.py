"""N-12-T10 — draft-run recompute job on activation (posted runs untouched; difference report
available), connected to ``numo9.payroll.activation.edition_activated``.

Acceptance (integration): activating an edition recomputes the calculated runs whose pay date it
now covers — their items, trace and snapshot come from the new edition — while posted runs keep
their figures; the difference report (job result, run snapshot, run summary) lists each changed
amount. Also: runs in approval are listed, not touched; runs paid before the new edition and runs
already on it are left alone; one job per activation; an audit event per recomputed run.
"""

from __future__ import annotations

import datetime as dt
import io
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.jobs.models import JobRun, JobStatus
from numo9.payroll import constants as constants_module
from numo9.payroll.models import PayrollEdition, PayRunItem, PayRunLine, PayRunStatus
from numo9.payroll.seed import SEED_FILES
from numo9.people import td1
from numo9.tenancy.context import org_context
from tests.job_helpers import deliver

pytestmark = pytest.mark.django_db
D = Decimal
OCTOBER = "T4127 October 2026 (test)"
#: The test edition: the July figures with EI at 1.70 % (maximum 68,900 × 1.70 % = 1,171.30).
EI_RATE, EI_MAX = "0.0170", "1171.30"


def october_edition(tmp_path: Path, effective_from: str = "2026-10-01") -> Path:
    """A copy of the seeded July edition, effective 1 October, with a higher EI rate."""
    july = next(p for p in SEED_FILES if "07" in Path(p).name)
    data = json.loads(Path(july).read_text())
    data["metadata"]["edition_name"] = OCTOBER
    data["metadata"]["effective_from"] = effective_from
    for row in data["statutory"]:
        if (row["plan"], row["code"]) == ("EI", "rate"):
            row["value"] = EI_RATE
        if (row["plan"], row["code"]) == ("EI", "max_premium"):
            row["value"] = EI_MAX
    path = tmp_path / "t4127-2026-10-test.json"
    path.write_text(json.dumps(data))
    return path


def load(path: Path | None = None) -> None:
    args = [str(path)] if path is not None else ["--seed"]
    call_command("load_payroll_edition", *args, "--activate", stdout=io.StringIO())


@pytest.fixture
def editions(db: Any) -> None:
    constants_module.clear_cache()
    td1.clear_cache()
    load()


def items(run: Any) -> dict[tuple[str, str], Decimal]:
    with org_context(run.organisation):
        return {
            (i.line.worker.legal_first_name, i.code): i.amount
            for i in PayRunItem.objects.filter(line__run=run).select_related("line__worker")
        }


def runs_in_every_state() -> dict[str, Any]:
    """Maya Chen and Omar Haddad on a bi-weekly schedule: a run paid 18 Sep (before October),
    a posted run paid 27 Nov, a submitted one paid 13 Nov and a calculated one paid 11 Dec."""
    from numo9.payroll.approvals import approve, submit_for_approval
    from numo9.payroll.population import create_regular_run
    from numo9.payroll.posting import post
    from numo9.payroll.runs import calculate
    from tests.payroll_run_helpers import chart_org, employee, payroll_team, schedule

    org = chart_org()
    team = payroll_team(org)
    sched = schedule(org)
    employee(org, sched, "Maya", "Chen")
    employee(org, sched, "Omar", "Haddad", annual_salary=D("92500.00"))

    def calculated(start: dt.date) -> Any:
        run = create_regular_run(sched, start, start + dt.timedelta(days=13), user=team["dana"])
        return calculate(run, team["dana"])

    september = calculated(dt.date(2026, 8, 30))
    submitted = submit_for_approval(calculated(dt.date(2026, 10, 25)), team["dana"])
    posted = approve(
        submit_for_approval(calculated(dt.date(2026, 11, 8)), team["dana"]), team["omar"]
    )
    post(posted, team["omar"])
    current = calculated(dt.date(2026, 11, 22))
    for run in (september, submitted, posted, current):
        run.refresh_from_db()
    return {
        "org": org,
        "team": team,
        "september": september,
        "submitted": submitted,
        "posted": posted,
        "current": current,
    }


def test_activation_recomputes_drafts_and_never_posted_runs(
    editions: None, sent: list[dict[str, Any]], tmp_path: Path
) -> None:
    from numo9.payroll.tasks import recompute_drafts_job

    ctx = runs_in_every_state()
    assert ctx["posted"].status == PayRunStatus.POSTED
    assert ctx["submitted"].status == PayRunStatus.SUBMITTED
    before = {name: items(ctx[name]) for name in ("september", "submitted", "posted", "current")}
    assert before["current"][("Maya", "ei")] == D("42.63")  # 1.63 % × 2,615.38
    sent.clear()
    load(october_edition(tmp_path))
    jobs = [m for m in sent if m["task"] == "numo9.payroll.recompute_drafts"]
    assert len(jobs) == 1  # one job per activation, started after the commit
    report = deliver(recompute_drafts_job, jobs[0])
    october = PayrollEdition.objects.get(name=OCTOBER)
    # Recomputed: the calculated run paid 11 Dec, with the new EI rate.
    assert [r["number"] for r in report["recomputed"]] == [ctx["current"].number]
    after = items(ctx["current"])
    assert after[("Maya", "ei")] == D("44.46")  # 1.70 % × 2,615.38
    assert after[("Maya", "ei_employer")] == D("62.24")  # 1.4 × 44.46
    changed = {(d["worker"], d["code"]): d for d in report["recomputed"][0]["differences"]}
    assert changed[("Maya Chen", "ei")]["before"] == "42.63"
    assert changed[("Maya Chen", "ei")]["after"] == "44.46"
    assert changed[("Maya Chen", "ei")]["change"] == "1.83"
    assert ("Omar Haddad", "ei_employer") in changed
    assert ("Maya Chen", "cpp") not in changed  # CPP figures unchanged
    ctx["current"].refresh_from_db()
    snap = ctx["current"].constants_snapshot
    assert snap["editions"]["ON"]["id"] == october.pk
    assert snap["recompute"]["edition"]["name"] == OCTOBER
    assert snap["recompute"]["differences"] == report["recomputed"][0]["differences"]
    with org_context(ctx["org"]):
        line = PayRunLine.objects.filter(run=ctx["current"]).first()
        assert line is not None and line.trace["edition"]["name"] == OCTOBER
    # Untouched: posted (kept its edition), in approval (listed), paid before October.
    assert items(ctx["posted"]) == before["posted"]
    assert items(ctx["submitted"]) == before["submitted"]
    assert items(ctx["september"]) == before["september"]
    assert report["posted_untouched"] == 1
    assert [r["number"] for r in report["in_approval"]] == [ctx["submitted"].number]
    assert report["failed"] == [] and report["edition"]["effective_from"] == "2026-10-01"
    ctx["posted"].refresh_from_db()
    assert ctx["posted"].constants_snapshot["editions"]["ON"]["name"] == "T4127 July 2026"
    # The job, the audit event and the run summary's report.
    job = JobRun._base_manager.get(task_name="numo9.payroll.recompute_drafts")
    assert job.status == JobStatus.SUCCEEDED
    assert job.result is not None and job.result["recomputed"]
    with org_context(ctx["org"]):
        event = AuditEvent.objects.get(
            action="payroll.payrun.recomputed", object_id=str(ctx["current"].public_id)
        )
    assert event.meta["edition"] == OCTOBER and event.meta["differences"] == len(changed)
    client = Client()
    client.force_login(ctx["team"]["dana"])
    url = f"/api/v1/o/{ctx['org'].public_id}/payroll/runs/{ctx['current'].public_id}"
    stamp = client.get(url).json()["computed_with"]
    assert stamp["editions"][0]["name"] == OCTOBER
    assert stamp["recompute"]["differences"] == report["recomputed"][0]["differences"]
    # A second run of the job (redelivery): the run is now on the new edition → unchanged.
    from numo9.payroll.statutory.recompute import recompute_for

    again = recompute_for(october)
    assert again["recomputed"] == [] and [r["number"] for r in again["unchanged"]] == [
        ctx["current"].number
    ]
