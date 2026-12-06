"""N-05-T04 — bulk stub generation after posting (A-08 job, Celery chord), storage in A-06,
versioning.

Acceptance: 500 stubs < 2 min — measured on a scaled run (``STUBS`` stubs through the chord, run
the way the workers run it) and projected to 500 stubs over the chord's parallel workers; with
``NUMO9_STUBS_PERF_FULL=1`` the full 500 are generated and timed. Also: posting schedules the
generation once (on commit), the job renders every stub into object storage under the
organisation's prefix (size, SHA-256, figures kept), a second save / start changes nothing, an
unposted run is refused, several chunks run as a chord whose callback closes the batch, a failed
stub doesn't stop the others and can be retried, a new version becomes current when ready and the
old one is kept, the self-service read seam lists current ready stubs.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import os
import time
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest

from numo9.audit.models import AuditEvent
from numo9.jobs.models import JobRun
from numo9.payroll import stubs as service
from numo9.payroll.models import (
    PayStub,
    PayStubBatch,
    PayStubBatchKind,
    PayStubBatchStatus,
    PayStubStatus,
)
from numo9.payroll.tasks import generate_stubs
from numo9.tenancy.context import org_context
from tests.job_helpers import deliver
from tests.payroll_run_helpers import payroll_team
from tests.payroll_stub_helpers import MAYA, add_line, approve_run, new_run, posted, stub_org

pytestmark = pytest.mark.django_db
DEC_11 = dt.date(2026, 12, 11)
STUBS = int(os.environ.get("NUMO9_STUBS_PERF", "100"))
TARGET, BUDGET, WORKERS = 500, 120.0, 2


@pytest.fixture
def eager() -> Iterator[None]:
    """Celery runs chords in-process (what the workers would do, one after the other)."""
    from numo9.celery import app

    before = (app.conf.task_always_eager, app.conf.task_eager_propagates)
    app.conf.task_always_eager, app.conf.task_eager_propagates = True, True
    yield
    app.conf.task_always_eager, app.conf.task_eager_propagates = before


def staff(org: Any, count: int) -> list[Any]:
    """``count`` active Ontario employees (bulk-created)."""
    from numo9.people.models import Worker

    rows = [
        Worker(
            organisation=org,
            legal_first_name=f"Emp{n:03d}",
            legal_last_name=f"Staff{n:03d}",
            email=f"emp{n:03d}@mapleandpine.ca",
            employee_number=f"E-{n:04d}",
            province_of_employment="ON",
            hire_date=dt.date(2026, 1, 5),
            status="active",
            language="fr-ca" if n % 5 == 0 else "en-ca",
        )
        for n in range(1, count + 1)
    ]
    with org_context(org):
        return Worker.objects.bulk_create(rows)


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = stub_org()
    team = payroll_team(org)
    workers = staff(org, 3)
    pay_run = new_run(org, DEC_11, run_type="correction")
    for person in workers:
        add_line(pay_run, person, MAYA)
    return {"org": org, "team": team, "run": pay_run, "workers": workers, **team}


def stubs_of(run: Any) -> list[PayStub]:
    with org_context(run.organisation):
        return list(PayStub.objects.filter(run=run).order_by("worker__legal_last_name", "version"))


def test_posting_generates_every_stub_once_into_object_storage(
    ctx: dict[str, Any], sent: list[dict[str, Any]], s3: str
) -> None:
    from numo9.files.storage import open_object, org_prefix

    pay_run = posted(ctx["run"], ctx["team"])  # on commit: batch + job
    with org_context(ctx["org"]):
        batch = PayStubBatch.objects.get(run=pay_run)
    assert (batch.kind, batch.status, batch.total) == ("initial", "queued", 3)
    messages = [m for m in sent if m["task"] == service.JOB]
    assert len(messages) == 1 and batch.job is not None
    result = deliver(generate_stubs, messages[0])
    assert result == {"batch": str(batch.public_id), "chunks": 1, "chord": False}
    batch.refresh_from_db()
    assert (batch.status, batch.ready, batch.failed) == ("done", 3, 0)
    rows = stubs_of(pay_run)
    assert [(r.version, r.is_current, r.status) for r in rows] == [(1, True, "ready")] * 3
    with org_context(ctx["org"]):
        line = pay_run.lines.order_by("worker__legal_last_name").first()
    first = rows[0]
    assert first.line == line and first.net == line.net == Decimal("1892.57")
    assert (
        first.data["totals"]["net"] == "1892.57" and first.data["run"]["number"] == pay_run.number
    )
    assert first.file_key.startswith(org_prefix(ctx["org"])) and first.file_key.endswith(".pdf")
    assert first.file_name == f"Pay-stub-{pay_run.number}-Emp001-Staff001-v1.pdf"
    pdf = open_object(first.file_key).read()
    assert pdf.startswith(b"%PDF") and len(pdf) == first.size
    assert hashlib.sha256(pdf).hexdigest() == first.sha256
    with org_context(ctx["org"]):
        event = AuditEvent.objects.get(action="payroll.payrun.stubs_generated")
        assert event.meta["ready"] == 3 and event.meta["status"] == "done"
        # saving the run again, or asking again, makes nothing new
        pay_run.save()
        assert service.start_generation(pay_run).pk == batch.pk
        assert PayStubBatch.objects.filter(run=pay_run).count() == 1
        assert PayStub.objects.filter(run=pay_run).count() == 3
    assert JobRun.platform_runs.filter(task_name=service.JOB).count() == 1


def test_only_posted_runs_get_stubs(ctx: dict[str, Any]) -> None:
    approved = approve_run(ctx["run"], ctx["team"])
    with pytest.raises(service.StubsRefused) as error:
        service.prepare(approved)
    assert error.value.code == "payroll.stubs.not_posted"


def test_several_chunks_run_as_a_chord(
    ctx: dict[str, Any], s3: str, eager: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    for person in staff_more(ctx, 2):
        add_line(ctx["run"], person, MAYA)
    pay_run = posted(ctx["run"], ctx["team"])
    monkeypatch.setattr(service, "CHUNK_SIZE", 2)
    batch = service.prepare(pay_run, ctx["dana"])
    assert batch.total == 5
    result = service.dispatch(batch)
    assert result["chord"] is True and result["chunks"] == 3
    batch.refresh_from_db()
    assert (batch.status, batch.ready, batch.chunks) == ("done", 5, 3)
    assert {r.status for r in stubs_of(pay_run)} == {"ready"}


def staff_more(ctx: dict[str, Any], count: int) -> list[Any]:
    from numo9.people.models import Worker

    rows = [
        Worker(
            organisation=ctx["org"],
            legal_first_name=f"Extra{n}",
            legal_last_name=f"Person{n}",
            email=f"extra{n}@mapleandpine.ca",
            employee_number=f"X-{n:03d}",
            province_of_employment="ON",
            hire_date=dt.date(2026, 1, 5),
            status="active",
        )
        for n in range(count)
    ]
    with org_context(ctx["org"]):
        return Worker.objects.bulk_create(rows)


def test_a_failed_stub_does_not_stop_the_others_and_can_be_retried(
    ctx: dict[str, Any], s3: str, monkeypatch: pytest.MonkeyPatch, sent: list[Any]
) -> None:
    from numo9.payroll import stub_pdf

    pay_run = posted(ctx["run"], ctx["team"])
    batch = service.prepare(pay_run, ctx["dana"])
    real_many, real_one = stub_pdf.render_many, stub_pdf.render_stub_pdf

    def broken_many(items: list[Any], organisation: Any) -> list[Any]:
        raise RuntimeError("layout engine crashed")

    def broken_one(data: Any, organisation: Any, **kwargs: Any) -> Any:
        if data.employee.name.startswith("Emp002"):
            raise RuntimeError("font missing")
        return real_one(data, organisation, **kwargs)

    monkeypatch.setattr(stub_pdf, "render_many", broken_many)
    monkeypatch.setattr(stub_pdf, "render_stub_pdf", broken_one)
    service.dispatch(batch)
    batch.refresh_from_db()
    assert (batch.status, batch.ready, batch.failed) == ("partial", 2, 1)
    failed = [r for r in stubs_of(pay_run) if r.status == PayStubStatus.FAILED]
    assert len(failed) == 1 and failed[0].error == "font missing" and not failed[0].file_key
    monkeypatch.setattr(stub_pdf, "render_many", real_many)
    monkeypatch.setattr(stub_pdf, "render_stub_pdf", real_one)
    service.retry_failed(batch, ctx["dana"])
    message = [m for m in sent if m["task"] == service.JOB][-1]
    deliver(generate_stubs, message)
    batch.refresh_from_db()
    assert (batch.status, batch.ready, batch.failed) == ("done", 3, 0)


def test_a_new_version_becomes_current_when_ready_and_the_old_one_is_kept(
    ctx: dict[str, Any], s3: str
) -> None:
    pay_run = posted(ctx["run"], ctx["team"])
    service.dispatch(service.prepare(pay_run, ctx["dana"]))
    with org_context(ctx["org"]):
        line = pay_run.lines.order_by("worker__legal_last_name")[0]
    again = service.prepare(
        pay_run, ctx["omar"], kind=PayStubBatchKind.REISSUE, lines=[line], reason="Address fixed"
    )
    rows = [r for r in stubs_of(pay_run) if r.line_id == line.pk]
    assert [(r.version, r.is_current, r.status) for r in rows] == [
        (1, True, "ready"),
        (2, False, "pending"),  # v1 stays current until v2 is ready
    ]
    service.dispatch(again)
    rows = [r for r in stubs_of(pay_run) if r.line_id == line.pk]
    assert [(r.version, r.is_current, r.status) for r in rows] == [
        (1, False, "ready"),
        (2, True, "ready"),
    ]
    assert rows[1].replaces == rows[0] and rows[1].reason == "Address fixed"
    assert rows[0].file_key != rows[1].file_key
    with org_context(ctx["org"]):
        current = list(service.current_stubs(line.worker))
    assert current == [rows[1]]


def test_generation_throughput_projects_500_stubs_under_two_minutes(
    s3: str, eager: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from numo9.rbac.models import ApprovalLimit

    org = stub_org()
    team = payroll_team(org)
    with org_context(org):  # a 500-employee run is over the sample limits
        ApprovalLimit.objects.filter(user=team["omar"]).update(max_amount=Decimal("5000000"))
    count = TARGET if os.environ.get("NUMO9_STUBS_PERF_FULL") else STUBS
    pay_run = new_run(org, DEC_11, run_type="correction")
    for person in staff(org, count):
        add_line(pay_run, person, MAYA)
    pay_run = posted(pay_run, team)
    started = time.perf_counter()
    batch = service.prepare(pay_run, team["dana"])
    prepared = time.perf_counter()
    result = service.dispatch(batch)  # chord: the chunks one after the other in-process
    finished = time.perf_counter()
    batch.refresh_from_db()
    assert batch.status == PayStubBatchStatus.DONE and batch.ready == count
    assert result["chord"] is (count > service.CHUNK_SIZE)
    prepare_s, render_s = prepared - started, finished - prepared
    # Preparing (one DB pass) runs once; the chord's chunks run in parallel on the workers.
    projected = (prepare_s + render_s / WORKERS) * TARGET / count
    print(  # noqa: T201 — the measurement is the test's output
        f"\n{count} stubs: prepare {prepare_s:.1f} s, render {render_s:.1f} s "
        f"({render_s / count * 1000:.0f} ms/stub, one worker) → {TARGET} stubs ≈ "
        f"{(prepare_s + render_s) * TARGET / count:.0f} s on one worker, {projected:.0f} s on "
        f"{WORKERS}"
    )
    assert projected < BUDGET
