"""Shared fixture of the self-service tests (M-06): Maple & Pine with two employees (Maya Chen,
Omar Haddad) linked to their own sign-ins, a posted pay run, generated T4 slips issued to them
(N-08-T18), an Ontario vacation policy with balances, a project to log time on and the purchase tax
code for claims."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.test import Client

from numo9.accounts.models import User
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember


def client_for(user: User) -> Client:
    c = Client()
    c.force_login(user)
    return c


def self_service_org() -> dict[str, Any]:
    from numo9.leave import ledger
    from numo9.leave.models import EntryKind
    from numo9.ledger.models import Account
    from numo9.payroll.posting import post
    from numo9.people.lifecycle import activate
    from numo9.people.models import Worker
    from numo9.rbac.models import Role, RolePermission
    from numo9.rbac.system_roles import sync_system_roles
    from numo9.tax.resolver import code_for
    from tests.leave_helpers import policy
    from tests.payroll_run_helpers import approved_run, chart_org, payroll_team
    from tests.people_helpers import link_user
    from tests.project_helpers import project
    from tests.yearend_helpers import issued, slip, slip_year

    sync_system_roles(Role, RolePermission)
    org = chart_org()
    team = payroll_team(org)
    pay_run = post(approved_run(org, team), team["dana"]).run
    with org_context(org):
        maya = Worker.objects.get(legal_first_name="Maya")
        omar = Worker.objects.get(legal_first_name="Omar")
    # The team's Omar Haddad (owner) is "owner"; "omar" is the employee (worker).
    t: dict[str, Any] = {**team, "owner": team["omar"], "org": org, "run": pay_run}
    t.update(maya=maya, omar=omar)
    for key, row in (("maya", maya), ("omar", omar)):
        user = User.objects.create_user(f"{key}.self@mapleandpine.ca", name=row.display_name)
        OrganisationMember.objects.create(organisation=org, user=user, role="employee")
        with org_context(org):
            if row.status == "draft":
                activate(row)
            link_user(row, user)
        t[f"u_{key}"] = user
        t[f"c_{key}"] = client_for(user)
    vacation = policy(org)
    with org_context(org):
        for row in (maya, omar):
            ledger.post(
                row,
                vacation,
                EntryKind.ACCRUAL,
                effective_date=dt.date(2026, 1, 31),
                days=Decimal("10"),
            )
        t["office"] = Account.objects.get(code="6080")
    t["vacation"] = vacation
    t["hst"] = code_for("purchase.ON.standard", "purchase", dt.date(2026, 6, 15), org)
    year = slip_year(org, 2025, status="generated")
    t["slip_maya"] = slip(
        year, slip_type="t4", worker=maya, province="ON", boxes={"14": Decimal("68000")}
    )
    t["slip_omar"] = slip(
        year, slip_type="t4", worker=omar, province="ON", boxes={"14": Decimal("92500")}
    )
    # issued to the employees (N-08-T18): what self-service shows
    t["issue_maya"], t["issue_omar"] = issued(t["slip_maya"]), issued(t["slip_omar"])
    t["project"] = project(org, "RENO-24", "Kitchen renovation")
    t["base"] = f"/api/v1/o/{org.public_id}/me"
    return t


def send(c: Client, method: str, url: str, body: Any = None, **query: Any) -> Any:
    if method == "get":
        return c.get(url, query)
    return getattr(c, method)(url, body or {}, content_type="application/json")


def claim_payload(t: dict[str, Any], **over: Any) -> dict[str, Any]:
    return {
        "title": "Client visit Kingston",
        "notes": "",
        "lines": [
            {
                "kind": "receipt",
                "date": "2026-06-15",
                "merchant": "Staples",
                "account": str(t["office"].public_id),
                "tax_code": str(t["hst"].public_id),
                "amount": "56.50",
            }
        ],
        **over,
    }
