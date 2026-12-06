"""N-01-T04 — run-level constants snapshot (JSON with edition ids) stored at calculation.

Acceptance (integration): a calculated run carries the snapshot — the edition id (and public id,
name, effective date) per province of its lines and the figures used — whatever path calculated
it (the state machine, the orchestrator, the API, the background job); it is plain JSON; a later
edition doesn't change it until the run is calculated again; the run summary shows the "computed
with" stamp; a reversal run keeps none.
"""

from __future__ import annotations

import datetime as dt
import io
import json
from typing import Any

import pytest
from django.core.management import call_command
from django.test import Client

from numo9.payroll import constants as constants_module
from numo9.payroll.constants import constants_for
from numo9.payroll.models import PayrollEdition, PayRun, PayRunStatus
from numo9.payroll.population import create_regular_run
from numo9.payroll.runs import calculate
from numo9.payroll.statutory.orchestrator import edition_ids
from numo9.people import td1
from numo9.people.provinces import change_province
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_run_helpers import PAY_DATE, PERIOD, employee, payroll_team, schedule

pytestmark = pytest.mark.django_db


@pytest.fixture
def editions(db: Any) -> None:
    constants_module.clear_cache()
    td1.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())


def two_provinces() -> tuple[Organisation, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    sched = schedule(org)
    employee(org, sched, "Maya", "Chen")
    lea = employee(org, sched, "Lea", "Tremblay")
    with org_context(org):
        change_province(lea, "QC", dt.date(2026, 2, 1))
    return org, sched


def test_calculated_run_carries_the_snapshot_with_edition_ids(editions: None) -> None:
    org, sched = two_provinces()
    run = create_regular_run(sched, *PERIOD)
    assert run.constants_snapshot == {}  # nothing before a calculation
    run = calculate(run)
    assert run.status == PayRunStatus.CALCULATED
    snap = PayRun._base_manager.get(pk=run.pk).constants_snapshot  # as stored
    july = PayrollEdition.objects.get(name="T4127 July 2026")
    assert {p: row["id"] for p, row in snap["editions"].items()} == {"ON": july.pk, "QC": july.pk}
    assert edition_ids(run) == {"ON": july.pk, "QC": july.pk}
    assert snap["editions"]["QC"]["name"] == "T4127 July 2026"
    assert snap["editions"]["QC"]["effective_from"] == "2026-07-01"
    # The figures used: Ontario CPP, Quebec QPP / QPIP.
    assert snap["constants"]["ON"] == constants_for(PAY_DATE, "ON").as_dict()
    assert snap["constants"]["ON"]["pension"]["max_contribution"] == "4230.45"
    assert snap["constants"]["QC"]["pension"]["plan"] == "QPP"
    assert snap["constants"]["QC"]["qpip"]["max_insurable"] == "103000"
    assert json.loads(json.dumps(snap)) == snap  # plain JSON


def test_every_calculation_path_stores_it(editions: None, sent: list[dict[str, Any]]) -> None:
    from numo9.payroll.statutory.orchestrator import start_calculation
    from numo9.payroll.tasks import calculate_run_job
    from tests.job_helpers import deliver

    org, sched = two_provinces()
    team = payroll_team(org)
    client = Client()
    client.force_login(team["dana"])
    run = create_regular_run(sched, *PERIOD, user=team["dana"])
    answer = client.post(f"/api/v1/o/{org.public_id}/payroll/runs/{run.public_id}/calculate")
    assert answer.status_code == 200, answer.content
    stamp = answer.json()["computed_with"]
    assert [(e["province"], e["name"], e["employees"]) for e in stamp["editions"]] == [
        ("ON", "T4127 July 2026", 1),
        ("QC", "T4127 July 2026", 1),
    ]
    assert stamp["missing"] == [] and stamp["calculated_at"]
    # The background job (a large run) stores the same snapshot.
    run.refresh_from_db()
    first = run.constants_snapshot
    run.constants_snapshot = {}
    run.save(update_fields=["constants_snapshot"])
    start_calculation(run)
    deliver(calculate_run_job, sent[-1])
    run.refresh_from_db()
    assert run.constants_snapshot["editions"] == first["editions"]


def test_a_later_edition_changes_nothing_until_recalculated(editions: None) -> None:
    from numo9.payroll.activation import activate_edition
    from numo9.payroll.models import EditionStatus
    from tests.payroll_helpers import make_edition

    org, sched = two_provinces()
    run = calculate(create_regular_run(sched, *PERIOD))
    before = run.constants_snapshot
    later = make_edition(name="T4127 November 2026", effective_from=dt.date(2026, 11, 1))
    later.transition(EditionStatus.VALIDATED)
    later.save()
    activate_edition(later)
    run.refresh_from_db()
    assert run.constants_snapshot == before  # stored, not looked up again
    summary_editions = {row["name"] for row in run.constants_snapshot["editions"].values()}
    assert summary_editions == {"T4127 July 2026"}


def test_reversal_run_keeps_no_snapshot(editions: None) -> None:
    from numo9.payroll.models import PayRunType

    org, sched = two_provinces()
    run = create_regular_run(sched, *PERIOD)
    with org_context(org):
        run.run_type = PayRunType.REVERSAL
        from numo9.payroll.statutory.orchestrator import store_snapshot

        store_snapshot(run, list(run.lines.all()))
    assert run.constants_snapshot == {}
