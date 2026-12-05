"""M-01-T09 — permissions hr.worker.view / edit, payroll.sin.view, payroll.bank.view; a password
(or authenticator) confirmation within 5 minutes for a reveal.

Acceptance: a user without payroll.sin.view gets 403 on the reveal endpoint. Also: the four
permissions are in the catalogue with their modules and risks; the system roles get them as the
plan splits them (HR sees and edits workers but can't reveal; Payroll sees workers and reveals;
payroll specialist both; employee nothing); without a fresh confirmation → 401
security.reauthentication_required; after it → the value, no-store, audited with the request's IP;
the bank reveal needs its own permission; another organisation's worker → 404.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.people import pii
from numo9.rbac.catalogue import Risk, catalogue
from numo9.rbac.system_roles import system_role
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.auth_helpers import API, PASSWORD, login, make_user
from tests.people_helpers import SIN_A, worker

pytestmark = pytest.mark.django_db

KEYS = ("hr.worker.view", "hr.worker.edit", "payroll.sin.view", "payroll.bank.view")


def test_catalogue_entries() -> None:
    found = {k: catalogue.get(k) for k in KEYS}
    assert {k: p.module for k, p in found.items()} == {
        "hr.worker.view": "hr",
        "hr.worker.edit": "hr",
        "payroll.sin.view": "payroll",
        "payroll.bank.view": "payroll",
    }
    assert found["payroll.sin.view"].risk == Risk.HIGH
    assert found["payroll.bank.view"].risk == Risk.HIGH


@pytest.mark.parametrize(
    ("scope", "role", "expected"),
    [
        ("organisation", "owner", set(KEYS)),
        ("organisation", "admin", set(KEYS)),
        ("organisation", "hr", {"hr.worker.view", "hr.worker.edit"}),
        ("organisation", "payroll", {"hr.worker.view", "payroll.sin.view", "payroll.bank.view"}),
        ("organisation", "employee", set()),
        ("organisation", "sales", set()),
        ("practice", "payroll_specialist", set(KEYS)),
        ("practice", "read_only", {"hr.worker.view", "payroll.sin.view", "payroll.bank.view"}),
    ],
)
def test_system_roles(scope: str, role: str, expected: set[str]) -> None:
    assert system_role(scope, role).permission_keys() & set(KEYS) == expected


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def maya(org: Organisation) -> Any:
    row = worker(org, sin=SIN_A)
    with org_context(org):
        pii.set_bank(row, "003", "12345", "0004521")
        row.save()
    return row


def member(org: Organisation, role: str, email: str) -> Client:
    OrganisationMember.objects.create(organisation=org, user=make_user(email), role=role)
    browser = Client()
    assert login(browser, email).status_code == 200
    return browser


def confirm_password(browser: Client) -> None:
    answer = browser.post(
        f"{API}/auth/reauthenticate", json.dumps({"password": PASSWORD}), "application/json"
    )
    assert answer.status_code == 200, answer.content


def url(org: Organisation, row: Any, what: str = "sin") -> str:
    return f"/api/v1/o/{org.public_id}/people/workers/{row.public_id}/reveal-{what}"


def test_without_sin_permission_403(org: Organisation, maya: Any) -> None:
    hr = member(org, "hr", "hr@mapleandpine.ca")
    confirm_password(hr)
    answer = hr.post(url(org, maya))
    assert answer.status_code == 403 and answer.json()["code"] == "permission.denied"
    assert hr.post(url(org, maya, "bank")).status_code == 403
    with org_context(org):
        assert not AuditEvent.objects.filter(action="security.value.revealed").exists()


def test_reveal_needs_recent_confirmation(org: Organisation, maya: Any) -> None:
    payroll = member(org, "payroll", "pay@mapleandpine.ca")
    first = payroll.post(url(org, maya))
    assert first.status_code == 401
    assert first.json()["code"] == "security.reauthentication_required"
    confirm_password(payroll)
    answer = payroll.post(url(org, maya), REMOTE_ADDR="198.51.100.20")
    assert answer.status_code == 200 and answer.json() == {"value": SIN_A}
    assert answer["Cache-Control"] == "no-store"
    bank = payroll.post(url(org, maya, "bank"))
    assert bank.json() == {"institution": "003", "transit": "12345", "account": "0004521"}
    with org_context(org):
        events = AuditEvent.objects.filter(action="security.value.revealed").order_by("created_at")
        assert [e.meta["field"] for e in events] == ["sin", "bank"]
        assert events[0].ip == "198.51.100.20"
        assert events[0].actor_user is not None
        assert events[0].actor_user.email == "pay@mapleandpine.ca"


def test_other_organisation_worker_404(org: Organisation, maya: Any) -> None:
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    theirs = worker(other, sin=SIN_A)
    payroll = member(org, "payroll", "pay@mapleandpine.ca")
    confirm_password(payroll)
    assert payroll.post(url(org, theirs)).status_code == 404
