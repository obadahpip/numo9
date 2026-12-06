"""N-10-T08 — security sweep: practice assignment revoked → 404 on every payroll endpoint of that
organisation.

Acceptance: access limited to assigned organisations (security sweep). Every organisation-scoped
endpoint of the payroll and HR areas of the real URLconf (``/o/<org>/payroll/…`` — runs,
schedules, pay items, stubs, register, remittances, year-end, ROE, holidays, practice access —
``/o/<org>/eft…``, ``/o/<org>/people/…``, ``/o/<org>/leave/…``, ``/o/<org>/hr-documents/…``) is
built with rows made by the A-01 sweep's factories, for an organisation a practice payroll
specialist works on. While assigned, most of them answer the specialist; after the assignment is
revoked — the practice assignment deactivated, the specialist taken off the assigned staff, or
(through a practice group, V-02) the organisation taken out of the group — every verb of every
endpoint answers 404 (405 for a verb the view lacks) on the very next request, with the same
browser session; the organisation also leaves the practice payroll overview. An organisation of
the same practice the specialist was never assigned to answers 404 throughout.
"""

from __future__ import annotations

import re
from typing import Any

import pytest
from django.test import Client

from numo9.tenancy.middleware import ORG_PATH_RE
from numo9.tenancy.models import PracticeAssignment, PracticeRole
from numo9.tenancy.sweep import (
    SAFE_STATUSES,
    VERBS,
    _values,
    build_path,
    iter_endpoints,
    make_row,
    view_model,
)
from numo9.workspace.groups import add_organisation, assign_staff, create_group, remove_organisation
from numo9.workspace.summary import rebuild_all
from tests.workspace_helpers import client_org, member, practice, user

pytestmark = [pytest.mark.django_db, pytest.mark.tenant_isolation]

#: The payroll specialist's areas inside an organisation.
AREAS = re.compile(r"^/api/v1/o/[^/]+/(payroll/|eft|people/|leave/|hr-documents/)")
OVERVIEW = "/api/v1/practice/payroll/overview"


def _payroll_paths(org: Any) -> list[str]:
    paths = []
    for endpoint in iter_endpoints():
        probe = build_path(endpoint, _values(endpoint, org, None))
        if probe is None or ORG_PATH_RE.match(probe) is None or not AREAS.match(probe):
            continue
        model = view_model(endpoint)
        row = make_row(model, org) if model else None
        path = build_path(endpoint, _values(endpoint, org, row))
        if path is not None:
            paths.append(path)
    return paths


def _reached(browser: Client, paths: list[str]) -> int:
    return sum(1 for path in paths if browser.get(path).status_code != 404)


def _leaks(browser: Client, paths: list[str]) -> list[str]:
    return [
        f"{verb.upper()} {path} → {status}"
        for path in paths
        for verb in VERBS
        if (status := getattr(browser, verb)(path).status_code) not in SAFE_STATUSES
    ]


def _overview(browser: Client, firm: Any) -> set[str]:
    answer = browser.get(OVERVIEW, {"practice": str(firm.public_id)})
    if answer.status_code != 200:
        return set()
    return {row["organisation"]["id"] for row in answer.json()["results"]}


def _world(via: str) -> dict[str, Any]:
    firm = practice("Northfield CPA LLP")
    person = user("priya@northfieldcpa.ca", name="Priya Nair")
    if via == "group":
        specialist = member(firm, person, role=PracticeRole.ACCOUNTANT)
        org = client_org(firm, "Maple & Pine Supply Co.")
        group = create_group(firm, "Payroll clients")
        add_organisation(group, org)
        assign_staff(group, specialist, role=PracticeRole.PAYROLL_SPECIALIST)
    else:
        specialist = member(firm, person, role=PracticeRole.PAYROLL_SPECIALIST)
        org = client_org(firm, "Maple & Pine Supply Co.", staff=[specialist])
        group = None
    never = client_org(firm, "Birch Holdings Inc.")  # same practice, never assigned to her
    rebuild_all()
    browser = Client(raise_request_exception=False)
    browser.force_login(person)
    return {
        "firm": firm,
        "specialist": specialist,
        "org": org,
        "never": never,
        "group": group,
        "browser": browser,
    }


@pytest.mark.parametrize("revocation", ["deactivated", "unassigned", "group"])
def test_revoked_assignment_gets_404_on_every_payroll_endpoint(revocation: str) -> None:
    world = _world("group" if revocation == "group" else "direct")
    browser: Client = world["browser"]
    paths = _payroll_paths(world["org"])
    never = _payroll_paths(world["never"])
    assert len(paths) > 100  # the sweep reaches the payroll / HR endpoints
    assert _reached(browser, paths) > len(paths) // 2  # access while assigned
    assert _leaks(browser, never) == []  # never assigned: nothing, ever
    assert _overview(browser, world["firm"]) == {str(world["org"].public_id)}

    if revocation == "deactivated":
        PracticeAssignment.objects.filter(organisation=world["org"]).update(active=False)
    elif revocation == "unassigned":
        assignment = PracticeAssignment.objects.get(organisation=world["org"])
        assignment.assigned_staff.remove(world["specialist"])
    else:
        remove_organisation(world["group"], world["org"])

    assert _leaks(browser, paths) == []
    assert _overview(browser, world["firm"]) == set()


def test_reassigned_specialist_gets_access_back() -> None:
    world = _world("direct")
    browser: Client = world["browser"]
    paths = _payroll_paths(world["org"])
    assignment = PracticeAssignment.objects.get(organisation=world["org"])
    assignment.active = False
    assignment.save()
    assert _leaks(browser, paths) == []
    assignment.active = True
    assignment.save()
    assert _reached(browser, paths) > len(paths) // 2
