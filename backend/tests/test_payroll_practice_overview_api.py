"""N-10-T05 — ``GET /api/v1/practice/payroll/overview`` (practice sweep).

Acceptance: sweep (practice). The practice "Payroll" view lists exactly the organisations the
member runs payroll for in that practice, most urgent first, with the next pay, run, remittance
due and counts per filter; ``filter`` / ``q`` / ``scope`` work, a bad filter is a 400. Practice
sweep: every organisation of the database that isn't assigned to the member never appears in any
filter or scope; a non-member, an unknown practice and another practice answer 404; signed out
401/403; a revoked assignment drops out on the next request, a suspended member gets 404.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client
from freezegun import freeze_time

from numo9.tenancy.models import Organisation, PracticeAssignment, PracticeRole
from tests.test_payroll_practice_overview import _world
from tests.workspace_helpers import member, practice, user

pytestmark = [pytest.mark.django_db, pytest.mark.tenant_isolation]

URL = "/api/v1/practice/payroll/overview"
NOW = "2026-12-06 15:00:00"  # Sunday Dec 6, 2026


def _get(person: Any, **params: str) -> Any:
    browser = Client(raise_request_exception=False)
    browser.force_login(person)
    with freeze_time(NOW, tick=True):
        return browser.get(URL, params)


def test_overview_rows_counts_and_links() -> None:
    w = _world()
    answer = _get(w["priya"], practice=str(w["firm"].public_id))
    assert answer.status_code == 200, answer.content
    data = answer.json()
    assert data["practice"] == {"id": str(w["firm"].public_id), "name": "Northfield CPA LLP"}
    assert data["today"] == "2026-12-06" and data["due_days"] == 14
    assert data["scope"] == "mine" and data["scopes"] == ["mine"]
    assert data["counts"] == {
        "all": 4,
        "attention": 3,
        "due": 3,
        "overdue": 1,
        "awaiting": 1,
        "remittances": 1,
        "no_schedule": 1,
    }
    names = [r["organisation"]["name"] for r in data["results"]]
    assert names == [
        "Harbour Café Ltd.",
        "Birch Holdings Inc.",
        "Maple & Pine Supply Co.",
        "Cedar Ridge Landscaping",
    ]
    harbour, birch, maple, cedar = data["results"]
    assert harbour["state"] == "overdue"
    assert harbour["next"]["pay_date"] == "2026-12-04" and harbour["next"]["days"] == -2
    assert harbour["next"]["schedule"]["name"] == "Weekly"
    assert harbour["next"]["run"] is None
    assert birch["awaiting_approval"] is True
    assert birch["next"]["run"]["status"] == "submitted"
    assert birch["next"]["run"]["id"] == str(w["birch_run"].public_id)
    assert maple["next"]["period_start"] == "2026-11-22"
    assert maple["next"]["days"] == 5
    assert maple["remittance"] == {
        **maple["remittance"],
        "due_date": "2026-12-15",
        "days": 9,
        "amount": "14212.30",
        "overdue": False,
        "agency": "cra",
    }
    assert cedar["state"] == "no_schedule" and cedar["next"] is None
    assert cedar["schedules"] == [] and cedar["open_off_cycle"] == 0


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("attention", ["Harbour Café Ltd.", "Birch Holdings Inc.", "Maple & Pine Supply Co."]),
        ("due", ["Harbour Café Ltd.", "Birch Holdings Inc.", "Maple & Pine Supply Co."]),
        ("overdue", ["Harbour Café Ltd."]),
        ("awaiting", ["Birch Holdings Inc."]),
        ("remittances", ["Maple & Pine Supply Co."]),
        ("no_schedule", ["Cedar Ridge Landscaping"]),
    ],
)
def test_filters(name: str, expected: list[str]) -> None:
    w = _world()
    data = _get(w["priya"], practice=str(w["firm"].public_id), filter=name).json()
    assert data["filter"] == name
    assert [r["organisation"]["name"] for r in data["results"]] == expected
    assert data["counts"]["all"] == 4  # counts are for the whole list


def test_search_and_bad_parameters() -> None:
    w = _world()
    firm = str(w["firm"].public_id)
    data = _get(w["priya"], practice=firm, q="maple").json()
    assert [r["organisation"]["name"] for r in data["results"]] == ["Maple & Pine Supply Co."]
    bad = _get(w["priya"], practice=firm, filter="everything")
    assert bad.status_code == 400
    assert bad.json()["code"] == "workspace.bad_filter" and bad.json()["field"] == "filter"
    assert _get(w["priya"], practice=firm, scope="galaxy").status_code == 400


def test_practice_sweep_unassigned_organisations_never_appear() -> None:
    w = _world()
    # More organisations of every kind in the database.
    other_firm = practice("Third CPA")
    sam = member(other_firm, user("sam@thirdcpa.ca", name="Sam"))
    from tests.workspace_helpers import client_org

    client_org(other_firm, "Third's Client", staff=[sam])
    client_org(w["firm"], "Another Unassigned Client")
    assigned = {str(w[k].public_id) for k in ("maple", "birch", "harbour", "cedar")}
    foreign = {
        str(pk) for pk in Organisation.objects.values_list("public_id", flat=True)
    } - assigned
    assert len(foreign) >= 6
    firm = str(w["firm"].public_id)
    for name in ("all", "attention", "due", "overdue", "awaiting", "remittances", "no_schedule"):
        for scope in ("mine", "all"):
            data = _get(w["priya"], practice=firm, filter=name, scope=scope).json()
            shown = {r["organisation"]["id"] for r in data["results"]}
            assert shown <= assigned, (name, scope)
            assert not shown & foreign
    # Another practice, an unknown one and a non-member: the same 404.
    assert _get(w["priya"], practice=str(other_firm.public_id)).status_code == 404
    assert _get(w["priya"], practice="7d5c6a3e-0000-4000-8000-000000000000").status_code == 404
    outsider = user("someone@else.ca")
    assert _get(outsider, practice=firm).status_code == 404
    anonymous = Client(raise_request_exception=False).get(URL, {"practice": firm})
    assert anonymous.status_code in (401, 403)


def test_practice_admin_scopes() -> None:
    w = _world()
    ada = user("ada@northfieldcpa.ca", name="Ada Admin")
    member(w["firm"], ada, role=PracticeRole.PRACTICE_ADMIN)
    firm = str(w["firm"].public_id)
    everything = _get(ada, practice=firm).json()
    assert everything["scope"] == "all" and everything["scopes"] == ["mine", "all"]
    assert everything["counts"]["all"] == 5  # + the unassigned client of the firm
    mine = _get(ada, practice=firm, scope="mine").json()
    assert mine["results"] == []


def test_revoked_assignment_and_suspended_member() -> None:
    from numo9.staff import members

    w = _world()
    firm = str(w["firm"].public_id)
    PracticeAssignment.objects.filter(organisation=w["harbour"]).update(active=False)
    data = _get(w["priya"], practice=firm).json()
    assert "Harbour Café Ltd." not in {r["organisation"]["name"] for r in data["results"]}
    members.suspend(w["member"])
    assert _get(w["priya"], practice=firm).status_code == 404


def test_openapi_documents_the_route() -> None:
    w = _world()
    browser = Client(raise_request_exception=False)
    browser.force_login(w["priya"])
    paths = browser.get("/api/schema/", {"format": "json"}).json()["paths"]
    assert "get" in paths[URL]
    assert dt.date(2026, 12, 6).isoweekday() == 7  # the fixture's "today" is a Sunday
