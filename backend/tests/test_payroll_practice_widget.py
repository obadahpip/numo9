"""N-10-T07 — practice home tile "Payroll due / remittances due" (V-04 widget, backend).

Acceptance (with the Playwright spec): the drill-down lists the organisations. The tile counts the
organisations of the dashboard's scope with payroll due (or overdue) or a remittance due, each
once; its items and its drill-down (the practice payroll API with filter=attention) are exactly
those organisations; only payroll specialists (practice role or group role) see it — the practice
home of admins and accountants is unchanged (V-04 budget); clients without Payroll are left out.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client
from freezegun import freeze_time

from numo9.tenancy.models import PracticeRole
from tests.test_payroll_practice_overview import _world
from tests.workspace_helpers import member, user

pytestmark = pytest.mark.django_db

NOW = "2026-12-06 15:00:00"


def _get(person: Any, url: str, **params: str) -> Any:
    browser = Client(raise_request_exception=False)
    browser.force_login(person)
    with freeze_time(NOW, tick=True):
        return browser.get(url, params)


def _tile(person: Any, practice: Any, **params: str) -> dict[str, Any] | None:
    from numo9.workspace.summary import rebuild_all

    rebuild_all()  # the directory rows (V-01) the tile's candidates come from
    answer = _get(person, "/api/v1/practice/dashboard", practice=str(practice.public_id), **params)
    assert answer.status_code == 200, answer.content
    return next((w for w in answer.json()["widgets"] if w["key"] == "payroll_due"), None)


def test_tile_counts_and_its_drill_down_lists_the_same_organisations() -> None:
    w = _world()
    tile = _tile(w["priya"], w["firm"])
    assert tile is not None and tile["status"] == "ok"
    assert tile["title"] == "Payroll due / remittances due"
    assert tile["count"] == 3
    assert tile["href"] == f"/p/{w['firm'].public_id}/payroll?filter=attention"
    names = [i["organisation_name"] for i in tile["items"]]
    assert names == ["Harbour Café Ltd.", "Birch Holdings Inc.", "Maple & Pine Supply Co."]
    maple = tile["items"][2]
    assert maple["payroll_due"] is True and maple["remittance_due"] is True
    assert maple["pay_date"] == "2026-12-11" and maple["remittance_due_date"] == "2026-12-15"
    drill = _get(
        w["priya"],
        "/api/v1/practice/payroll/overview",
        practice=str(w["firm"].public_id),
        filter="attention",
    ).json()
    assert [r["organisation"]["id"] for r in drill["results"]] == [
        i["organisation_id"] for i in tile["items"]
    ]
    assert drill["counts"]["attention"] == tile["count"]


def test_shown_to_payroll_specialists_only() -> None:
    from numo9.workspace.groups import add_organisation, assign_staff, create_group

    w = _world()
    ada = user("ada@northfieldcpa.ca", name="Ada Admin")
    member(w["firm"], ada, role=PracticeRole.PRACTICE_ADMIN)
    assert _tile(ada, w["firm"]) is None  # admins use the practice Payroll page
    tom_user = user("tom@northfieldcpa.ca", name="Tom Becker")
    tom = member(w["firm"], tom_user, role=PracticeRole.ACCOUNTANT)
    assert _tile(tom_user, w["firm"]) is None
    # A payroll specialist role through a practice group shows it, over the group's clients.
    group = create_group(w["firm"], "Retail clients")
    add_organisation(group, w["maple"])
    assign_staff(group, tom, role=PracticeRole.PAYROLL_SPECIALIST)
    tile = _tile(tom_user, w["firm"])
    assert tile is not None and tile["count"] == 1
    assert [i["organisation_name"] for i in tile["items"]] == ["Maple & Pine Supply Co."]


def test_clients_without_payroll_in_their_package_are_not_counted() -> None:
    from tests.entitlement_helpers import package, subscribe

    w = _world()
    subscribe(w["maple"], package("accounting_only", ["accounting"]))
    tile = _tile(w["priya"], w["firm"])
    assert tile is not None and tile["count"] == 2
    assert "Maple & Pine Supply Co." not in {i["organisation_name"] for i in tile["items"]}
