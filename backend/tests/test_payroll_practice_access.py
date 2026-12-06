"""N-10-T02 — practice role Payroll specialist → the organisation's payroll permission set.

Acceptance: permissions resolved via the assignment. A practice payroll specialist assigned to an
organisation (directly or through a practice group) gets the payroll / HR set there **as the
organisation allows it**: approving pay runs and revealing the full SIN are off until granted,
anything else can be withheld; nothing without an active assignment; the specialist's other
roles, practice admins and organisation members are untouched; approval limits apply; a changed
setting applies on the next request (no cross-request cache). The API: owners change it, practice
staff can't.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.payroll import practice_access as access
from numo9.payroll.models import PracticePayrollAccess
from numo9.rbac.approvals import ApprovalLimitExceeded, assert_can_approve, effective_limit
from numo9.rbac.models import ApprovalLimit, Role, RoleScope
from numo9.rbac.resolver import has_perm, organisation_permissions, permission_cache
from numo9.tenancy.context import org_context
from numo9.tenancy.models import (
    OrganisationMember,
    OrganisationRole,
    PracticeAssignment,
    PracticeRole,
)
from numo9.workspace.groups import add_organisation, assign_staff, create_group
from tests.workspace_helpers import client_org, member, practice, user

pytestmark = pytest.mark.django_db

APPROVE = "payroll.runs.approve"
SIN = "payroll.sin.view"
PREPARE = "payroll.runs.prepare"
POST = "payroll.runs.post"
BANK = "payroll.bank.view"


def _world() -> dict[str, Any]:
    firm = practice("Northfield CPA LLP")
    omar = user("omar@mapleandpine.ca", name="Omar Haddad")
    priya_user = user("priya@northfieldcpa.ca", name="Priya Nair")
    priya = member(firm, priya_user, role=PracticeRole.PAYROLL_SPECIALIST)
    org = client_org(firm, "Maple & Pine Supply Co.", staff=[priya], owner=omar)
    other = client_org(firm, "Birch Holdings Inc.")  # served by the firm, Priya not assigned
    return {
        "firm": firm,
        "omar": omar,
        "priya": priya_user,
        "member": priya,
        "org": org,
        "other": other,
    }


def test_default_set_has_payroll_but_not_approve_or_sin() -> None:
    w = _world()
    keys = organisation_permissions(w["priya"], w["org"])
    assert {PREPARE, POST, BANK, "payroll.schedules.manage", "hr.worker.edit"} <= keys
    assert APPROVE not in keys
    assert SIN not in keys
    # Exactly the role's set minus the grant-only permissions.
    assert keys == access.role_keys() - access.GRANT_ONLY
    # The role itself still selects them (the policy, not the role, takes them away).
    assert access.role_keys() >= access.GRANT_ONLY


def test_nothing_without_an_active_assignment() -> None:
    w = _world()
    assert organisation_permissions(w["priya"], w["other"]) == frozenset()
    PracticeAssignment.objects.filter(organisation=w["org"]).update(active=False)
    assert organisation_permissions(w["priya"], w["org"]) == frozenset()


def test_organisation_grants_and_withholds() -> None:
    w = _world()
    access.set_access(w["org"], granted=[SIN, APPROVE], withheld=[POST, BANK])
    keys = organisation_permissions(w["priya"], w["org"])
    assert SIN in keys and APPROVE in keys
    assert POST not in keys and BANK not in keys
    assert PREPARE in keys
    # Another organisation keeps the defaults.
    third = client_org(w["firm"], "Lakeshore Dental Clinic", staff=[w["member"]])
    assert SIN not in organisation_permissions(w["priya"], third)
    assert POST in organisation_permissions(w["priya"], third)


def test_group_role_goes_through_the_same_policy() -> None:
    w = _world()
    tom_user = user("tom@northfieldcpa.ca", name="Tom Becker")
    tom = member(w["firm"], tom_user, role=PracticeRole.ACCOUNTANT)
    retail = create_group(w["firm"], "Retail clients")
    add_organisation(retail, w["org"])
    assign_staff(retail, tom, role=PracticeRole.PAYROLL_SPECIALIST)
    keys = organisation_permissions(tom_user, w["org"])
    assert PREPARE in keys
    assert SIN not in keys  # payroll specialist through the group: grant-only off
    access.set_access(w["org"], granted=[SIN], withheld=[])
    assert SIN in organisation_permissions(tom_user, w["org"])


def test_other_roles_are_untouched() -> None:
    w = _world()
    # An organisation member with the Payroll role keeps SIN reveal and approval.
    dana = user("dana@mapleandpine.ca", name="Dana Lee")
    OrganisationMember.objects.create(
        organisation=w["org"], user=dana, role=OrganisationRole.PAYROLL
    )
    access.set_access(w["org"], granted=[], withheld=[PREPARE])
    assert {SIN, APPROVE, PREPARE} <= organisation_permissions(dana, w["org"])
    # A practice admin of the same practice too.
    ada = user("ada@northfieldcpa.ca", name="Ada Admin")
    member(w["firm"], ada, role=PracticeRole.PRACTICE_ADMIN)
    assert {SIN, APPROVE, PREPARE} <= organisation_permissions(ada, w["org"])
    # A specialist who is also an organisation member keeps what the membership gives.
    OrganisationMember.objects.create(
        organisation=w["org"], user=w["priya"], role=OrganisationRole.PAYROLL
    )
    assert {SIN, PREPARE} <= organisation_permissions(w["priya"], w["org"])
    # The owner keeps everything.
    assert {SIN, APPROVE} <= organisation_permissions(w["omar"], w["org"])


def test_setting_change_applies_on_the_next_request() -> None:
    w = _world()
    with permission_cache():  # one request
        assert not has_perm(w["priya"], w["org"], SIN)
        access.set_access(w["org"], granted=[SIN], withheld=[])
        assert not has_perm(w["priya"], w["org"], SIN)  # the same request keeps its answer
    with permission_cache():  # the next request
        assert has_perm(w["priya"], w["org"], SIN)


def test_approval_limits_apply_to_the_specialist() -> None:
    w = _world()
    access.set_access(w["org"], granted=[APPROVE], withheld=[])
    role = Role.objects.get(is_system=True, scope=RoleScope.PRACTICE, key="payroll_specialist")
    with org_context(w["org"]):
        ApprovalLimit.objects.create(
            organisation=w["org"], role=role, doc_type="pay_run", max_amount=Decimal("10000")
        )
        ApprovalLimit.objects.create(
            organisation=w["org"], user=w["omar"], doc_type="pay_run", max_amount=Decimal("50000")
        )
    assert effective_limit(w["priya"], "pay_run", organisation=w["org"]) == Decimal("10000.00")
    assert assert_can_approve(
        w["priya"], "pay_run", Decimal("9000"), organisation=w["org"]
    ) == Decimal("10000.00")
    with pytest.raises(ApprovalLimitExceeded) as refused:
        assert_can_approve(w["priya"], "pay_run", Decimal("24850.12"), organisation=w["org"])
    assert [a.name for a in refused.value.next_approvers] == ["Omar Haddad"]


def test_routing_never_names_a_specialist_without_delegated_approval() -> None:
    from numo9.payroll.approvals import next_approvers
    from tests.payroll_run_helpers import priced_run

    w = _world()
    role = Role.objects.get(is_system=True, scope=RoleScope.PRACTICE, key="payroll_specialist")
    with org_context(w["org"]):
        ApprovalLimit.objects.create(
            organisation=w["org"], role=role, doc_type="pay_run", max_amount=Decimal("90000")
        )
        ApprovalLimit.objects.create(
            organisation=w["org"], user=w["omar"], doc_type="pay_run", max_amount=Decimal("50000")
        )
    run = priced_run(w["org"], "2615.38")
    assert [a.name for a in next_approvers(run)] == ["Omar Haddad"]
    access.set_access(w["org"], granted=[APPROVE], withheld=[])
    assert [a.name for a in next_approvers(run)] == ["Omar Haddad", "Priya Nair"]


@pytest.mark.parametrize(
    ("granted", "withheld", "field"),
    [
        (["payroll.runs.prepare"], [], "granted"),  # not grant-only
        ([], [SIN], "withheld"),  # grant-only: not withheld, just not granted
        ([], ["sales.invoice.view"], "withheld"),  # not the role's payroll / HR permission
        (["payroll.nope"], [], "granted"),
    ],
)
def test_set_access_refuses_other_permissions(
    granted: list[str], withheld: list[str], field: str
) -> None:
    w = _world()
    with pytest.raises(access.PracticeAccessError) as refused:
        access.set_access(w["org"], granted=granted, withheld=withheld)
    assert field in refused.value.message_dict
    assert refused.value.error_dict[field][0].code == "payroll.practice_access.unknown_permission"


def test_setting_is_audited_and_one_per_organisation() -> None:
    from numo9.audit.models import AuditEvent

    w = _world()
    access.set_access(w["org"], granted=[SIN], withheld=[])
    access.set_access(w["org"], granted=[], withheld=[POST])
    with org_context(w["org"]):
        assert PracticePayrollAccess.objects.count() == 1
        actions = list(
            AuditEvent.objects.filter(object_type="payroll.PracticePayrollAccess")
            .order_by("id")
            .values_list("action", flat=True)
        )
    assert actions == [
        "payroll.practicepayrollaccess.created",
        "payroll.practicepayrollaccess.updated",
    ]


def test_access_rows_list_defaults_and_current_state() -> None:
    w = _world()
    access.set_access(w["org"], granted=[SIN], withheld=[POST])
    rows = {row["key"]: row for row in access.access_rows(w["org"])}
    assert rows[SIN] == {**rows[SIN], "grant_only": True, "default": False, "allowed": True}
    assert rows[APPROVE]["allowed"] is False and rows[APPROVE]["default"] is False
    assert rows[POST]["allowed"] is False and rows[POST]["default"] is True
    assert rows[PREPARE]["allowed"] is True
    assert all(row["module"] in {"payroll", "hr"} for row in rows.values())


# ---- API -----------------------------------------------------------------------------------


def _client(person: Any) -> Client:
    browser = Client(raise_request_exception=False)
    browser.force_login(person)
    return browser


def _url(org: Any) -> str:
    return f"/api/v1/o/{org.public_id}/payroll/practice-access"


def test_api_owner_reads_and_changes() -> None:
    w = _world()
    owner = _client(w["omar"])
    got = owner.get(_url(w["org"]))
    assert got.status_code == 200, got.content
    data = got.json()
    assert data["can_change"] is True
    assert data["practices"] == [
        {
            "id": str(w["firm"].public_id),
            "name": "Northfield CPA LLP",
            "role": "full_service",
            "specialists": ["Priya Nair"],
        }
    ]
    assert data["granted"] == [] and data["withheld"] == []
    put = owner.put(
        _url(w["org"]),
        {"granted": [SIN], "withheld": [POST]},
        content_type="application/json",
    )
    assert put.status_code == 200, put.content
    assert put.json()["granted"] == [SIN]
    with permission_cache():
        assert has_perm(w["priya"], w["org"], SIN)
        assert not has_perm(w["priya"], w["org"], POST)
    bad = owner.put(
        _url(w["org"]), {"granted": [PREPARE], "withheld": []}, content_type="application/json"
    )
    assert bad.status_code == 400
    assert bad.json()["code"] == "payroll.practice_access.unknown_permission"


def test_api_practice_staff_cannot_change() -> None:
    w = _world()
    ada = user("ada@northfieldcpa.ca", name="Ada Admin")
    member(w["firm"], ada, role=PracticeRole.PRACTICE_ADMIN)
    admin = _client(ada)
    assert admin.get(_url(w["org"])).json()["can_change"] is False
    refused = admin.put(
        _url(w["org"]), {"granted": [SIN], "withheld": []}, content_type="application/json"
    )
    assert refused.status_code == 403
    assert refused.json()["code"] == "payroll.practice_access.organisation_only"
    # The specialist can neither read the roles screen nor change it.
    specialist = _client(w["priya"])
    assert specialist.get(_url(w["org"])).status_code == 403
    assert (
        specialist.put(
            _url(w["org"]), {"granted": [SIN], "withheld": []}, content_type="application/json"
        ).status_code
        == 403
    )
    # Unassigned organisation: 404.
    assert specialist.get(_url(w["other"])).status_code == 404
