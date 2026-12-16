"""Y-03-T04…T13 — the app's additions to the employee self-service (``/api/v1/me/employee/*``):
the next pay date on the home card (the employee's pay schedule, after the last posted regular
run), the pay stub's employer contributions and YTD column per item (tie-out with the register
line), leave balances at the end of a past year, the leave preview's overlap / past-dated checks,
and a leave request that is never made twice for one ``Idempotency-Key`` (the app's send queue)
with its attachments (your own uploads only)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core.cache import cache
from django.test import Client

from numo9.payroll import periods
from numo9.payroll.run_models import PayItemKind, PayRunItem, PaySchedule
from numo9.people.me_api import next_pay
from numo9.tenancy.context import org_context
from tests.request_helpers import document
from tests.test_mobile_me_employee import BASE, call
from tests.test_mobile_me_employee import t as t  # noqa: F401  (the shared fixture)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _fresh_cache() -> None:
    cache.clear()


def leave_body(t: dict[str, Any], start: str, end: str, **extra: Any) -> dict[str, Any]:
    return {"policy": str(t["vacation"].public_id), "start_date": start, "end_date": end, **extra}


def test_home_card_has_the_next_pay_date_of_the_schedule(t: dict[str, Any]) -> None:
    card = call(t["m_maya"], "get", "").json()["cards"]["next_pay"]
    assert card is not None
    with org_context(t["org"]):
        schedule = t["run"].schedule
        expected = [
            p
            for p in periods.upcoming(schedule, dt.date.today(), 3)
            if p.pay_date > t["run"].pay_date
        ][0]
    assert card["pay_date"] == expected.pay_date.isoformat()
    assert card["period_start"] == expected.start.isoformat()
    assert card["schedule"] == schedule.name and card["frequency"] == schedule.frequency
    assert dt.date.fromisoformat(card["pay_date"]) >= dt.date.today()


def test_next_pay_after_the_last_posted_run_and_none_without_an_active_schedule(
    t: dict[str, Any],
) -> None:
    with org_context(t["org"]):
        run = t["run"]
        # on the day of the posted run, its pay date is already paid: the next one is shown
        on_payday = next_pay(t["maya"], today=run.pay_date)
        assert on_payday is not None and on_payday["pay_date"] > run.pay_date
        PaySchedule.objects.filter(pk=run.schedule_id).update(active=False)
        assert next_pay(t["maya"]) is None
    assert call(t["m_maya"], "get", "").json()["cards"]["next_pay"] is None


def test_pay_stub_employer_contributions_and_ytd_column_tie_out(t: dict[str, Any]) -> None:
    with org_context(t["org"]):
        line = t["run"].lines.get(worker=t["maya"])
        items = list(PayRunItem.objects.filter(line=line))
    body = call(t["m_maya"], "get", f"/pay-stubs/{line.public_id}").json()
    employer = {i["code"]: i["amount"] for i in body["employer_contributions"]}
    assert employer == {i.code: f"{i.amount:.2f}" for i in items if i.kind == PayItemKind.EMPLOYER}
    assert employer["cpp_employer"] == "143.27" and employer["ei_employer"] == "59.68"
    by_code = body["year_to_date"]["by_code"]
    # one posted run this year: the YTD column equals this pay, item by item
    for item in items:
        assert by_code[item.kind][item.code] == f"{item.amount:.2f}", item.code
    assert by_code["statutory"] == body["year_to_date"]["statutory"]
    earnings = sum(Decimal(v) for v in by_code["earning"].values())
    assert f"{earnings:.2f}" == body["year_to_date"]["gross"] == body["gross"]
    # employer contributions are information: never in the employee's deductions
    assert not {i["code"] for i in body["deductions"]} & set(employer)


def test_leave_balances_of_a_past_year_and_the_year_list(t: dict[str, Any]) -> None:
    this_year = dt.date.today().year
    now = call(t["m_maya"], "get", "/leave").json()
    assert now["year"] == this_year and now["years"][0] == this_year
    assert now["balances"][0]["entitlement"] is not None
    last = call(t["m_maya"], "get", "/leave", year=str(this_year - 1)).json()
    assert last["as_of"] == f"{this_year - 1}-12-31"
    # the 10 days were accrued on 31 Jan 2026: none at the end of 2025
    if this_year == 2026:
        assert last["balances"][0]["days"] == "0" and now["balances"][0]["days"] == "10"
    future = call(t["m_maya"], "get", "/leave", year=str(this_year + 1))
    assert future.status_code == 400 and "year" in future.json()["errors"][0]["attr"]


def test_preview_checks_overlap_and_past_dated(t: dict[str, Any]) -> None:
    c = t["m_maya"]
    future = dt.date.today() + dt.timedelta(days=30)
    while future.weekday() != 0:
        future += dt.timedelta(days=1)
    start, end = future.isoformat(), (future + dt.timedelta(days=2)).isoformat()
    clear = call(c, "get", "/leave/preview", **leave_body(t, start, end)).json()
    assert clear["checks"] == [] and clear["requested"] == "3"
    made = call(c, "post", "/leave/requests", leave_body(t, start, end)).json()
    again = call(c, "get", "/leave/preview", **leave_body(t, end, end)).json()
    (overlap,) = again["checks"]
    assert overlap["code"] == "leave.request.overlap" and overlap["verdict"] == "fix"
    assert [r["id"] for r in overlap["requests"]] == [made["id"]]
    editing = call(c, "get", "/leave/preview", exclude=made["id"], **leave_body(t, end, end))
    assert editing.json()["checks"] == []
    past = (dt.date.today() - dt.timedelta(days=7)).isoformat()
    old = call(c, "get", "/leave/preview", **leave_body(t, past, past)).json()
    assert {"code": "leave.request.past_dated", "verdict": "check"} in old["checks"]
    # another employee's overlapping leave is none of Maya's business
    other = call(t["m_omar"], "get", "/leave/preview", **leave_body(t, end, end)).json()
    assert other["checks"] == []


def test_one_idempotency_key_makes_one_request(t: dict[str, Any]) -> None:
    c: Client = t["m_maya"]
    body = leave_body(t, "2027-02-01", "2027-02-02", note="Family visit")
    first = c.post(
        f"{BASE}/leave/requests", body, content_type="application/json", HTTP_IDEMPOTENCY_KEY="k-1"
    )
    assert first.status_code == 201, first.json()
    replay = c.post(
        f"{BASE}/leave/requests", body, content_type="application/json", HTTP_IDEMPOTENCY_KEY="k-1"
    )
    assert replay.status_code == 201 and replay.json()["id"] == first.json()["id"]
    assert replay.headers["Idempotent-Replayed"] == "true"
    listed = call(c, "get", "/leave/requests").json()["results"]
    assert [r["id"] for r in listed] == [first.json()["id"]]
    # a refused request frees its key: the corrected one goes through
    refused = c.post(
        f"{BASE}/leave/requests",
        leave_body(t, "2027-02-02", "2027-02-02"),
        content_type="application/json",
        HTTP_IDEMPOTENCY_KEY="k-2",
    )
    assert refused.status_code == 400 and refused.json()["errors"][0]["code"] == (
        "leave.request.overlap"
    )
    fixed = c.post(
        f"{BASE}/leave/requests",
        leave_body(t, "2027-02-03", "2027-02-03"),
        content_type="application/json",
        HTTP_IDEMPOTENCY_KEY="k-2",
    )
    assert fixed.status_code == 201, fixed.json()


def test_attachments_are_your_own_uploads(t: dict[str, Any]) -> None:
    c = t["m_maya"]
    mine = document(t["org"], "doctor-note.pdf", by=t["u_maya"])
    theirs = document(t["org"], "omar.pdf", by=t["u_omar"])
    refused = call(
        c,
        "post",
        "/leave/requests",
        leave_body(t, "2027-03-01", "2027-03-01", attachments=[str(theirs.public_id)]),
    )
    assert refused.status_code == 400 and refused.json()["code"] == "self_service.leave_document"
    assert call(c, "get", "/leave/requests").json()["results"] == []  # nothing half-made
    made = call(
        c,
        "post",
        "/leave/requests",
        leave_body(t, "2027-03-01", "2027-03-01", attachments=[str(mine.public_id)]),
    )
    assert made.status_code == 201, made.json()
    assert made.json()["attachments"] == [{"id": str(mine.public_id), "name": "doctor-note.pdf"}]
    detail = call(c, "get", f"/leave/requests/{made.json()['id']}").json()
    assert detail["attachments"] == made.json()["attachments"]
