"""M-03-T14 — a manual leave balance adjustment appears in the audit log.

Acceptance: "Adjustment appears in audit". The adjustment made through the API (the Leave tab's
drawer) is in the audit log of the organisation — in the record history the tab's History button
opens (``audit/records/leave.LeaveEntry/<id>``) and in the audit viewer's ``?scope=leave`` list —
with who made it, the days and hours and the reason; the ledger keeps it as an append-only line.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.leave import ledger
from numo9.leave.apps import LEAVE_AUDIT_TYPES
from numo9.leave.models import EntryKind
from numo9.rbac.models import Role, RolePermission
from numo9.rbac.system_roles import sync_system_roles
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.leave_helpers import employee, policy

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def t() -> dict[str, Any]:
    sync_system_roles(Role, RolePermission)
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    owner = User.objects.create_user("dana@mapleandpine.ca", password="x" * 12, name="Dana Owen")
    OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
    hr = User.objects.create_user("priya@mapleandpine.ca", password="x" * 12, name="Priya Singh")
    OrganisationMember.objects.create(organisation=org, user=hr, role="hr")
    maya = employee(org, hire_date=dt.date(2022, 3, 12))
    p = policy(org)
    with org_context(org):
        ledger.post(maya, p, EntryKind.ACCRUAL, effective_date=dt.date(2026, 6, 26), days=D("4.8"))
    client = Client()
    client.force_login(hr)
    owner_client = Client()
    owner_client.force_login(owner)
    return {"org": org, "maya": maya, "policy": p, "hr": client, "owner": owner_client}


def test_an_adjustment_appears_in_the_audit_log(t: dict[str, Any]) -> None:
    org = t["org"]
    made = t["hr"].post(
        f"/api/v1/o/{org.public_id}/leave/adjustments",
        {
            "worker": str(t["maya"].public_id),
            "policy": str(t["policy"].public_id),
            "hours": "1.5",
            "effective_date": "2026-12-02",
            "reason": "Correction: 1.5 h of a March request not taken",
        },
        content_type="application/json",
    )
    assert made.status_code == 201, made.content
    entry = made.json()
    assert (entry["days"], entry["hours"], entry["balance"]["days"]) == ("0.2", "1.5", "5")
    # the record history the Leave tab's History button opens
    history = (
        t["owner"]
        .get(f"/api/v1/o/{org.public_id}/audit/records/leave.LeaveEntry/{entry['id']}")
        .json()
    )
    [event] = history["results"]
    assert event["verb"] == "created" and event["actor"]["user"]["name"] == "Priya Singh"
    changes = {c["field"]: c["new"] for c in event["changes"]}
    assert changes["reason"] == "Correction: 1.5 h of a March request not taken"
    assert changes["kind"] == "adjustment"
    # the audit viewer, filtered on the leave scope
    assert "leave.LeaveEntry" in LEAVE_AUDIT_TYPES
    listed = (
        t["owner"]
        .get(f"/api/v1/o/{org.public_id}/audit/events", {"scope": "leave", "from": "2026-01-01"})
        .json()["results"]
    )
    assert entry["id"] in {e["record"]["id"] for e in listed}
    # the ledger line stays as it was posted (append-only)
    statement = (
        t["hr"]
        .get(
            f"/api/v1/o/{org.public_id}/leave/balances/statement",
            {"worker": str(t["maya"].public_id), "policy": str(t["policy"].public_id)},
        )
        .json()["results"]
    )
    assert [(x["kind"], x["reason"], x["balance_days"]) for x in statement] == [
        ("accrual", "", "4.8"),
        ("adjustment", "Correction: 1.5 h of a March request not taken", "5"),
    ]
