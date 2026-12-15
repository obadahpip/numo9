"""T-05H-T35 — warranty feature-adjustment intake and register: the issue form opens a register
entry (module, Schedule A item, behaviours, requester); triage compares the effort with the
task-card size; the decision follows Agreement 12.3 / §11 (adjustment vs change request, a reason
to decide otherwise, a target release for an adjustment); delivered; the monthly CSV export."""

from __future__ import annotations

import csv
import datetime as dt
import io
from decimal import Decimal
from io import StringIO
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command

from numo9.audit.models import AuditEvent
from numo9.support import warranty
from numo9.support.models import (
    AdjustmentDecision,
    AdjustmentStatus,
    Kind,
    SupportRequest,
    WarrantyAdjustment,
)
from tests.test_support_webhook import deliver, issue

pytestmark = pytest.mark.django_db
FORM = (
    "### Module\n\nSales\n\n### Schedule A item\n\nD-03\n\n### Current behaviour\n\n"
    "The invoice list can't be sorted by due date.\n\n### Wanted behaviour\n\n"
    "Sort by due date.\n\n### Why it matters\n\n_No response_\n\n"
    "### Requested by (client role)\n\nProfitex decision-maker\n"
)


@pytest.fixture(autouse=True)
def _secret(settings: Any) -> None:
    settings.NUMO9_SUPPORT_GITHUB_WEBHOOK_SECRET = "hook-secret-for-tests"  # noqa: S105


def opened() -> WarrantyAdjustment:
    payload = issue(
        31, "warranty-adjustment", title="[Adjustment] Sort invoices by due date", body=FORM
    )
    assert deliver({"action": "opened", "issue": payload}).status_code == 200
    return WarrantyAdjustment.objects.get(request__github_number=31)


def test_issue_form_opens_the_register_entry() -> None:
    entry = opened()
    assert entry.title == "Sort invoices by due date"
    assert (entry.module, entry.schedule_a_item) == ("sales", "D-03")
    assert entry.requested_by == "Profitex decision-maker"
    assert "due date" in entry.current_behaviour and entry.wanted_behaviour == "Sort by due date."
    assert entry.decision == AdjustmentDecision.PENDING
    assert entry.request is not None and entry.request.kind == Kind.WARRANTY_ADJUSTMENT
    # A second delivery of the same issue doesn't open a second entry.
    deliver({"action": "labeled", "issue": issue(31, "warranty-adjustment", body=FORM)})
    assert WarrantyAdjustment.objects.count() == 1


@pytest.mark.parametrize(
    ("refines", "effort", "expected"),
    [
        (True, "1.5", AdjustmentDecision.ADJUSTMENT),
        (True, "3.0", AdjustmentDecision.ADJUSTMENT),  # 2 task cards: still comparable
        (True, "3.5", AdjustmentDecision.CHANGE_REQUEST),
        (False, "1.0", AdjustmentDecision.CHANGE_REQUEST),  # new behaviour, whatever the size
    ],
)
def test_effort_against_the_task_card(refines: bool, effort: str, expected: str) -> None:
    entry = warranty.triage(opened(), refines_existing=refines, effort_hours=Decimal(effort))
    decision, why = warranty.proposal(entry)
    assert decision == expected
    assert f"{Decimal(effort)} h = " in why and "task card" in why


def test_decision_rules_and_delivery() -> None:
    entry = opened()
    with pytest.raises(ValidationError) as refused:
        warranty.decide(entry, "adjustment", decided_by="GMA lead", target_release="1.6.0")
    assert refused.value.code == "not_triaged"
    warranty.triage(entry, refines_existing=True, effort_hours=Decimal("6"))
    with pytest.raises(ValidationError) as refused:
        warranty.decide(entry, "adjustment", decided_by="GMA lead", target_release="1.6.0")
    assert refused.value.code == "reason_required"
    warranty.decide(entry, "change_request", decided_by="GMA lead", today=dt.date(2027, 1, 12))
    entry.refresh_from_db()
    assert entry.status == AdjustmentStatus.CLOSED and "§11" in entry.decision_reason
    assert SupportRequest.objects.get(pk=entry.request_id or 0).kind == Kind.CHANGE_REQUEST

    small = opened_second()
    warranty.triage(small, refines_existing=True, effort_hours=Decimal("2"))
    with pytest.raises(ValidationError) as refused:
        warranty.decide(small, "adjustment", decided_by="GMA lead")
    assert refused.value.code == "target_release"
    warranty.decide(small, "adjustment", decided_by="GMA lead", target_release="1.6.0")
    warranty.delivered(small, release="1.6.0", today=dt.date(2027, 2, 3))
    small.refresh_from_db()
    assert small.status == AdjustmentStatus.DELIVERED and small.delivered_on == dt.date(2027, 2, 3)
    actions = set(AuditEvent.platform_events.values_list("action", flat=True))
    assert {"support.warranty.opened", "support.warranty.triaged", "support.warranty.decided",
            "support.warranty.delivered"} <= actions  # fmt: skip


def opened_second() -> WarrantyAdjustment:
    payload = issue(32, "warranty-adjustment", title="[Adjustment] Default due date", body=FORM)
    deliver({"action": "opened", "issue": payload})
    return WarrantyAdjustment.objects.get(request__github_number=32)


def test_command_and_monthly_export() -> None:
    out = StringIO()
    call_command(
        "warranty_register", "add", "--title", "French PDF footer", "--module", "sales",
        "--schedule-a", "X-02", "--requested-by", "Client", stdout=out,
    )  # fmt: skip
    entry = WarrantyAdjustment.objects.get()
    ref = f"WA-{entry.pk}"
    call_command("warranty_register", "triage", ref, "--effort", "1", "--refines", stdout=out)
    assert "rule: adjustment" in out.getvalue()
    call_command(
        "warranty_register", "decide", ref, "--decision", "adjustment", "--by", "GMA lead",
        "--release", "1.6.1", stdout=out,
    )  # fmt: skip
    export = StringIO()
    call_command("warranty_register", "export", stdout=export)
    [row] = list(csv.DictReader(io.StringIO(export.getvalue())))
    assert row["number"] == ref and row["task_cards"] == "0.7" and row["decision"] == "adjustment"
    assert row["target_release"] == "1.6.1" and row["status"] == "scheduled"
    with pytest.raises(CommandError, match="No register entry"):
        call_command("warranty_register", "delivered", "WA-999999")
