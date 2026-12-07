"""T-05-T02 — cut-over checklist: seeded from the runbook by step id, executed in order behind
the go/no-go gate, timed, with rollback notes; console API with platform permissions."""

from __future__ import annotations

import datetime as dt

import pytest
from django.core.management import call_command
from django.test import Client
from django.utils import timezone

from numo9.audit.models import AuditEvent
from numo9.golive import checklist
from numo9.golive.models import CutoverStep, StepStatus
from tests.test_platform_lists import staff
from tests.workspace_helpers import user

pytestmark = pytest.mark.django_db
API = "/api/v1/platform/cutover"


def seeded() -> list[CutoverStep]:
    checklist.seed()
    return list(CutoverStep.objects.all())


def test_steps_json_is_the_runbook_table() -> None:
    call_command("seed_cutover_checklist", "--check")
    steps = checklist.planned_steps()
    assert [s["key"] for s in steps] == [f"CO-{n:02d}" for n in range(14)]
    deploy = steps[3]
    assert deploy["owner_role"] == "DevOps" and deploy["planned_minutes"] == 20
    assert deploy["rollback_note"].startswith("Redeploy the previous tag")


def test_seed_upserts_by_id_and_keeps_progress() -> None:
    steps = seeded()
    assert len(steps) == 14 and steps[0].key == "CO-00"
    admin = user("lead@numo9.ca")
    checklist.start("CO-00", admin)
    rows = checklist.planned_steps()
    rows[1]["planned_minutes"] = 25
    rows.append({**rows[-1], "key": "CO-99", "title": "New step"})
    result = checklist.seed(rows)
    assert result == {"added": ["CO-99"], "updated": ["CO-01"], "orphaned": []}
    assert CutoverStep.objects.get(key="CO-00").status == StepStatus.RUNNING  # kept
    assert checklist.seed(rows[:3])["orphaned"][0] == "CO-03"  # reported, never deleted
    assert CutoverStep.objects.filter(key="CO-03").exists()


def test_gate_order_timing_and_rollback_rules() -> None:
    seeded()
    lead = user("lead@numo9.ca")
    with pytest.raises(checklist.CutoverRefused) as gate:
        checklist.start("CO-01", lead)
    assert gate.value.code == "golive.gate_open"
    checklist.start("CO-00", lead)
    with pytest.raises(checklist.CutoverRefused) as skip_gate:
        checklist.skip("CO-00", lead, "no")
    assert skip_gate.value.code == "golive.gate_skip"
    step = checklist.finish("CO-00", lead, "Go — all criteria met")
    assert step.status == StepStatus.DONE and step.note == "Go — all criteria met"
    with pytest.raises(checklist.CutoverRefused) as order:
        checklist.start("CO-03", lead)
    assert order.value.code == "golive.out_of_order" and "CO-01, CO-02" in str(order.value)
    checklist.start("CO-01", lead)
    CutoverStep.objects.filter(key="CO-01").update(
        started_at=timezone.now() - dt.timedelta(minutes=12)
    )
    assert checklist.finish("CO-01", lead).actual_minutes == 12
    with pytest.raises(checklist.CutoverRefused) as no_note:
        checklist.skip("CO-02", lead, "  ")
    assert no_note.value.code == "golive.note_required"
    checklist.skip("CO-02", lead, "Snapshot taken by the provider")
    checklist.start("CO-03", lead)
    with pytest.raises(checklist.CutoverRefused) as later:
        checklist.roll_back("CO-01", lead, "undo")
    assert later.value.code == "golive.later_steps"
    rolled = checklist.roll_back("CO-03", lead, "Health gate failed; previous tag redeployed")
    assert rolled.status == StepStatus.ROLLED_BACK
    assert checklist.reopen("CO-03", lead).status == StepStatus.PENDING
    actions = list(
        AuditEvent.objects.unscoped(reason="test")
        .filter(object_type="golive.CutoverStep")
        .values_list("action", flat=True)
    )
    assert "golive.cutover.step.rolled_back" in actions and "golive.cutover.step.skipped" in actions


def test_console_api_reads_and_runs_steps_with_platform_permissions() -> None:
    seeded()
    owner = staff("platform_owner")
    support = staff("platform_support")
    listed = owner.get(API).json()
    assert len(listed["steps"]) == 14 and listed["gate"] == "pending"
    assert listed["planned_minutes"] == sum(s["planned_minutes"] for s in checklist.planned_steps())
    assert support.get(API).status_code == 200  # console view may read
    assert support.post(f"{API}/CO-00/start").status_code == 403
    started = owner.post(f"{API}/CO-00/start", {"note": ""}, content_type="application/json")
    assert started.status_code == 200 and started.json()["status"] == "running"
    assert started.json()["started_by"]
    refused = owner.post(f"{API}/CO-05/start")
    assert refused.status_code == 409 and refused.json()["code"] == "golive.gate_open"
    named = owner.patch(f"{API}/CO-05", {"owner_name": "Dana Lee"}, content_type="application/json")
    assert named.json()["owner_name"] == "Dana Lee"
    assert owner.post(f"{API}/CO-77/start").status_code == 404
    assert owner.post(f"{API}/CO-00/explode").status_code == 404
    outsider = Client()
    outsider.force_login(user("dana@maple.ca"))
    assert outsider.get(API).status_code in (403, 404)
