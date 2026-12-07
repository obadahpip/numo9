"""O-03-T13 — practice home tile "Outstanding document requests" (V-04 drill-down).

Acceptance: the tile's count equals the count of the list its link opens, for "my organisations"
and for the whole practice. Also: drafts, completed and cancelled requests aren't outstanding;
the items name the requests; the tile needs practice.requests.view.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from django.test import Client

from numo9.practice import docrequests
from numo9.practice.docrequests import ItemInput
from numo9.practice.requests_widget import KEY
from numo9.tenancy.models import OrganisationMember, OrganisationRole
from tests.practice_helpers import EngagementWorld
from tests.request_helpers import draft, items, sent
from tests.workspace_helpers import user

pytestmark = pytest.mark.django_db
DASHBOARD = "/api/v1/practice/dashboard"
LIST = "/api/v1/practice/document-requests"


def _browser(person: Any) -> Client:
    browser = Client()
    browser.force_login(person)
    return browser


@pytest.fixture
def w() -> EngagementWorld:
    world = EngagementWorld()
    sent(world, title="Year-end 2026")
    done = sent(world, title="GST Q3", items=[ItemInput("Bank")])
    docrequests.mark_not_applicable(items(done)[0], user=world.sam, reason="n/a", staff=True)
    draft(world, title="Not sent")
    gone = sent(world, title="Gone")
    docrequests.cancel(gone, user=world.sam, reason="Client left")
    OrganisationMember.objects.create(
        organisation=world.erable, user=user("eve@erable.ca"), role=OrganisationRole.OWNER
    )
    erable = docrequests.create_request(world.firm, world.erable, items=[ItemInput("Bank")])
    docrequests.send(erable)
    return world


def _tile(browser: Client, w: EngagementWorld, scope: str) -> dict[str, Any]:
    body = browser.get(DASHBOARD, {"practice": str(w.firm.public_id), "scope": scope}).json()
    return next(widget for widget in body["widgets"] if widget["key"] == KEY)


@pytest.mark.parametrize(
    ("who", "scope", "expected"),
    [
        ("sam", "mine", 1),  # Maple & Pine's year-end request
        ("admin", "all", 2),  # + Érable's
        ("admin", "mine", 0),  # the admin isn't assigned to any client
    ],
)
def test_tile_count_equals_the_drill_down_list(
    w: EngagementWorld, who: str, scope: str, expected: int
) -> None:
    browser = _browser(w.sam if who == "sam" else w.admin_user)
    tile = _tile(browser, w, scope)
    assert tile["status"] == "ok" and tile["kind"] == "count"
    assert tile["title"] == "Outstanding document requests"
    assert tile["count"] == expected
    link = urlparse(tile["href"])
    assert link.path == f"/p/{w.firm.public_id}/document-requests"
    params = {k: v[0] for k, v in parse_qs(link.query).items()}
    assert params["outstanding"] == "yes"
    assert ("scope" in params) == (scope == "mine")
    listing = browser.get(LIST, {"practice": str(w.firm.public_id), **params}).json()
    assert listing["count"] == tile["count"]
    assert sorted(r["id"] for r in listing["requests"]) == sorted(i["id"] for i in tile["items"])


def test_items_and_visibility(w: EngagementWorld) -> None:
    tile = _tile(_browser(w.sam), w, "mine")
    [row] = tile["items"]
    assert row["title"] == "Year-end 2026" and row["organisation_name"] == "Maple & Pine Supply Co."
    assert row["due_date"] == "2027-02-15" and row["percent"] == 0
    from tests.workspace_helpers import member

    outsider = user("pat@lakeview.ca")
    member(w.firm, outsider, "payroll_specialist")
    keys = [
        widget["key"]
        for widget in _browser(outsider)
        .get(DASHBOARD, {"practice": str(w.firm.public_id)})
        .json()["widgets"]
    ]
    assert KEY in keys  # practice.requests.view is every practice role's
