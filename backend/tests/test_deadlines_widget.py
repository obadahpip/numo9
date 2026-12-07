"""O-04-T16 — the organisation's mini-calendar widget (K-05) and the organisation deadline list it
shares with the O-05 portal. Acceptance: the widget equals the list — its rows are exactly the
rows ``GET o/<org>/deadlines`` answers for the same range; tenant sweep of the route."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client
from freezegun import freeze_time

from numo9.dashboard.widgets import LIBRARY
from numo9.deadlines.custom import add_custom
from numo9.deadlines.engine import regenerate
from numo9.deadlines.widget import KEY, month_grid
from numo9.tax.registrations import create_registration
from numo9.tenancy.sweep import run_sweep
from tests.deadline_helpers import seeded  # noqa: F401 - fixture
from tests.taxpayment_flow_helpers import ready

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("seeded")]

day = dt.date


def _client(person: Any) -> Client:
    browser = Client()
    browser.force_login(person)
    return browser


def test_month_grid_is_the_screen_grid() -> None:
    assert month_grid(day(2026, 7, 20)) == (day(2026, 6, 29), day(2026, 8, 2))
    assert month_grid(day(2027, 2, 10)) == (day(2027, 2, 1), day(2027, 2, 28))


@freeze_time("2026-07-20 15:00:00")
def test_widget_equals_the_list() -> None:
    ctx = ready()
    org, owner = ctx["org"], ctx["owner"]
    create_registration(
        org,
        type="qst",
        number="1234567890TQ0001",
        effective_from=day(2026, 1, 1),
        frequency="monthly",
        today=day(2026, 7, 20),
    )
    add_custom(org, title="Board meeting docs", due_date=day(2026, 7, 28))
    regenerate(org, today=day(2026, 7, 20))
    assert KEY in LIBRARY
    browser = _client(owner)
    widget = browser.get(f"/api/v1/o/{org.public_id}/dashboard/widgets/{KEY}")
    assert widget.status_code == 200, widget.content
    body = widget.json()
    assert body["range"] == {"from": "2026-06-29", "to": "2026-08-02"}
    listed = browser.get(f"/api/v1/o/{org.public_id}/deadlines", body["range"])
    assert listed.status_code == 200
    rows = listed.json()["deadlines"]
    assert body["items"] == rows  # the widget equals the list
    assert {r["type"] for r in rows} >= {"qst_return", "qst_payment", "custom"}
    assert [r["status"] for r in body["next"]] and all(
        r["status"] not in ("filed", "paid") for r in body["next"]
    )
    assert len(body["next"]) <= 3
    assert body["next"][0]["due_date"] >= "2026-07-20"


@freeze_time("2026-07-20 15:00:00")
def test_org_list_range_and_tenant_sweep() -> None:
    ctx = ready()
    org, owner = ctx["org"], ctx["owner"]
    add_custom(org, title="Mine", due_date=day(2026, 7, 28))
    browser = _client(owner)
    default = browser.get(f"/api/v1/o/{org.public_id}/deadlines").json()
    assert default["range"] == {"from": "2026-07-13", "to": "2026-09-18"}
    assert [d["label"] for d in default["deadlines"]] == ["Mine"]
    bad = browser.get(f"/api/v1/o/{org.public_id}/deadlines", {"from": "2026", "to": "x"})
    assert bad.status_code == 400
    results = run_sweep(urlconf="tests.deadlines_sweep_urls")
    assert [r.problems for r in results if not r.ok] == []
    assert any(r.kind == "scoped" for r in results)
