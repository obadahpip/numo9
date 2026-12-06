"""M-03-T07 — LeaveRequest model and its lifecycle (draft / submitted / approved / rejected /
cancelled).

Acceptance: an approved request posts its "taken" entry exactly once. Also: working days
(weekdays less the province's statutory holidays, M-03-T08) with half days, hours and the
year-end split, the balance preview
(ok / check / fix, pending requests), submit refusals (no working day, overlap, balance, negative
limit), reject reason, cancel (approved leave given back), leave without a balance, validation,
the database checks, illegal transitions and the audit trail.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.audit.models import AuditEvent
from numo9.leave import ledger, requests, working_days
from numo9.leave.models import EntryKind, LeaveEntry, LeaveError, LeaveRequest, RequestStatus
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.leave_helpers import employee, policy

pytestmark = pytest.mark.django_db
D = Decimal
d = dt.date


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def setup(org: Organisation) -> dict[str, Any]:
    w = employee(org, hire_date=d(2020, 1, 6))
    p = policy(org, allow_negative=True, negative_limit_days=D("3"))
    strict = policy(org, name="Vacation (strict)")
    with org_context(org):
        ledger.post(w, p, EntryKind.ACCRUAL, effective_date=d(2026, 6, 30), days=D("5"))
        ledger.post(w, strict, EntryKind.ACCRUAL, effective_date=d(2026, 6, 30), days=D("5"))
    return {"worker": w, "policy": p, "strict": strict}


def code(error: LeaveError) -> str:
    return str(next(iter(error.error_dict.values()))[0].code)


def test_working_days_weekdays_half_days_and_the_year_split(org: Organisation) -> None:
    w = employee(org)
    span = working_days.count(w, d(2026, 12, 21), d(2027, 1, 1))
    # Mon 21 Dec – Fri 1 Jan: 10 weekdays − Christmas, Boxing Day observed Mon 28, New Year's
    # Day (Ontario, M-03-T08) = 7 — the wireframe m03-321 arithmetic
    assert span.days == D("7") and span.by_year == {2026: D("7")}
    across = working_days.count(w, d(2026, 12, 29), d(2027, 1, 5))
    assert across.by_year == {2026: D("3"), 2027: D("2")}
    assert working_days.count(w, d(2026, 12, 19), d(2026, 12, 20)).days == 0  # a weekend
    half = working_days.count(
        w, d(2026, 7, 13), d(2026, 7, 15), starts_afternoon=True, ends_morning=True
    )
    assert half.days == D("2")


def test_create_works_out_days_and_hours(org: Organisation, setup: dict[str, Any]) -> None:
    w, p = setup["worker"], setup["policy"]
    with org_context(org):
        r = requests.create(w, p, d(2026, 7, 13), d(2026, 7, 15), note="Cottage")
        assert (r.status, r.days, r.hours_total) == ("draft", D("3"), D("22.50"))
        part = requests.create(w, p, d(2026, 8, 3), d(2026, 8, 3), hours=D("3"))
        assert (part.days, part.hours_total) == (D("0.4"), D("3.00"))


@pytest.mark.parametrize(
    ("dates", "fields", "expected"),
    [
        ((d(2026, 7, 15), d(2026, 7, 13)), {}, "leave.request.dates"),
        ((d(2026, 7, 13), d(2026, 7, 14)), {"hours": D("3")}, "leave.request.hours_one_day"),
        ((d(2026, 7, 13), d(2026, 7, 13)), {"hours": D("30")}, "leave.request.hours"),
        (
            (d(2026, 7, 13), d(2026, 7, 13)),
            {"hours": D("3"), "ends_morning": True},
            "leave.request.hours_and_half",
        ),
        (
            (d(2026, 7, 13), d(2026, 7, 13)),
            {"starts_afternoon": True, "ends_morning": True},
            "leave.request.half_day",
        ),
    ],
)
def test_validation(
    org: Organisation,
    setup: dict[str, Any],
    dates: tuple[dt.date, dt.date],
    fields: dict[str, Any],
    expected: str,
) -> None:
    with org_context(org), pytest.raises(LeaveError) as caught:
        requests.create(setup["worker"], setup["policy"], *dates, **fields)
    assert code(caught.value) == expected


def test_database_checks(org: Organisation, setup: dict[str, Any]) -> None:
    base: dict[str, Any] = {
        "organisation": org,
        "worker": setup["worker"],
        "policy": setup["policy"],
    }
    bad: list[dict[str, Any]] = [
        {"start_date": d(2026, 7, 15), "end_date": d(2026, 7, 13)},
        {"start_date": d(2026, 7, 13), "end_date": d(2026, 7, 14), "hours": D("3")},
        {"start_date": d(2026, 7, 13), "end_date": d(2026, 7, 13), "status": "pending"},
    ]
    with org_context(org):
        for fields in bad:
            with transaction.atomic(), pytest.raises(IntegrityError):
                LeaveRequest.objects.bulk_create([LeaveRequest(**base, **fields)])


def test_an_approved_request_posts_its_taken_entry_exactly_once(
    org: Organisation, setup: dict[str, Any]
) -> None:
    w, p = setup["worker"], setup["policy"]
    with org_context(org):
        r = requests.create(w, p, d(2026, 7, 13), d(2026, 7, 15))
        requests.submit(r)
        r = requests.approve(r)
        assert r.status == "approved" and r.decided_at is not None
        entries = list(LeaveEntry.objects.filter(request=r))
        assert [(e.kind, e.effective_date, e.days, e.hours) for e in entries] == [
            ("taken", d(2026, 7, 13), D("-3"), D("-22.50"))
        ]
        # posting again (a retried job, a double click reaching the service) adds nothing
        assert requests.post_taken(r) == 0
        with pytest.raises(LeaveError) as caught:
            requests.approve(r)
        assert code(caught.value) == "leave.request.transition"
        assert LeaveEntry.objects.filter(request=r).count() == 1
        assert ledger.balance(w, p).days == D("2")


def test_leave_across_the_year_end_is_taken_in_each_year(
    org: Organisation, setup: dict[str, Any]
) -> None:
    w, p = setup["worker"], setup["policy"]
    with org_context(org):
        r = requests.create(w, p, d(2026, 12, 28), d(2027, 1, 4))
        # Mon 28 Dec (Boxing Day observed) and Fri 1 Jan are Ontario holidays (M-03-T08)
        assert r.days == D("4")
        requests.submit(r)
        requests.approve(r)
        assert [
            (e.effective_date, e.days, e.source_key.rsplit(":", 1)[1])
            for e in LeaveEntry.objects.filter(request=r).order_by("effective_date")
        ] == [(d(2026, 12, 28), D("-3"), "2026"), (d(2027, 1, 1), D("-1"), "2027")]


def test_preview_verdicts_and_pending_requests(org: Organisation, setup: dict[str, Any]) -> None:
    w, p, strict = setup["worker"], setup["policy"], setup["strict"]
    with org_context(org):
        ok = requests.preview(w, p, d(2026, 7, 13), d(2026, 7, 15))
        assert (ok.available, ok.requested, ok.after, ok.verdict) == (D("5"), D("3"), D("2"), "ok")
        check = requests.preview(w, p, d(2026, 7, 13), d(2026, 7, 20))  # 6 days, 1 below zero
        assert (check.after, check.verdict) == (D("-1"), "check")
        fix = requests.preview(w, p, d(2026, 7, 13), d(2026, 7, 24))  # 10 days: 5 below
        assert (fix.verdict, fix.code) == ("fix", "leave.request.negative_limit")
        none = requests.preview(w, strict, d(2026, 7, 13), d(2026, 7, 20))
        assert (none.verdict, none.code) == ("fix", "leave.request.balance")
        pending = requests.create(w, p, d(2026, 8, 3), d(2026, 8, 5))
        requests.submit(pending)
        assert requests.preview(w, p, d(2026, 9, 1), d(2026, 9, 1)).available == D("2")


def test_submit_refusals(org: Organisation, setup: dict[str, Any]) -> None:
    w, p, strict = setup["worker"], setup["policy"], setup["strict"]
    with org_context(org):
        weekend = requests.create(w, p, d(2026, 7, 18), d(2026, 7, 19))
        over = requests.create(w, strict, d(2026, 8, 3), d(2026, 8, 10))
        first = requests.create(w, p, d(2026, 7, 13), d(2026, 7, 14))
        requests.submit(first)
        overlap = requests.create(w, p, d(2026, 7, 14), d(2026, 7, 16))
        for request, expected in [
            (weekend, "leave.request.no_days"),
            (over, "leave.request.balance"),
            (overlap, "leave.request.overlap"),
        ]:
            with pytest.raises(LeaveError) as caught:
                requests.submit(request)
            assert code(caught.value) == expected
        with pytest.raises(LeaveError) as caught:
            requests.submit(over)
        assert "only 5 are available" in str(caught.value.error_dict["end_date"][0].message)


def test_reject_needs_a_reason_and_cancel(org: Organisation, setup: dict[str, Any]) -> None:
    w, p = setup["worker"], setup["policy"]
    with org_context(org):
        r = requests.create(w, p, d(2026, 7, 13), d(2026, 7, 15))
        requests.submit(r)
        with pytest.raises(LeaveError) as caught:
            requests.reject(r, reason="  ")
        assert code(caught.value) == "leave.request.reason"
        r = requests.reject(r, reason="Inventory count that week")
        assert (r.status, r.decision_reason) == ("rejected", "Inventory count that week")
        with pytest.raises(LeaveError):
            requests.cancel(r)  # rejected is final
        draft = requests.create(w, p, d(2026, 9, 1), d(2026, 9, 1))
        assert requests.cancel(draft).status == "cancelled"
        approved = requests.create(w, p, d(2026, 10, 5), d(2026, 10, 6))
        requests.submit(approved)
        requests.approve(approved)
        assert ledger.balance(w, p).days == D("3")
        approved = requests.cancel(approved, reason="Plans changed")
        assert ledger.balance(w, p).days == D("5")  # given back by an adjustment
        kinds = list(
            LeaveEntry.objects.filter(request=approved).order_by("pk").values_list("kind", "days")
        )
        assert kinds == [("taken", D("-2")), ("adjustment", D("2"))]
        assert requests.allowed(approved) == []


def test_leave_without_a_balance_posts_nothing(org: Organisation) -> None:
    w = employee(org)
    unpaid = policy(
        org,
        name="Unpaid",
        leave_type="unpaid",
        accrual_method="none",
        follows_rule=False,
        jurisdiction="",
    )
    with org_context(org):
        r = requests.create(w, unpaid, d(2026, 7, 13), d(2026, 7, 31))
        assert requests.preview(w, unpaid, d(2026, 7, 13), d(2026, 7, 31)).verdict == "ok"
        requests.submit(r)
        requests.approve(r)
        assert LeaveEntry.objects.filter(request=r).count() == 0


def test_lifecycle_is_audited(org: Organisation, setup: dict[str, Any]) -> None:
    with org_context(org):
        r = requests.create(setup["worker"], setup["policy"], d(2026, 7, 13), d(2026, 7, 13))
        requests.submit(r)
        requests.approve(r)
    events = (
        AuditEvent.objects.unscoped(reason="test")
        .filter(object_type="leave.LeaveRequest", object_id=str(r.public_id))
        .order_by("id")
    )
    assert [e.action for e in events] == [
        "leave.leaverequest.created",
        "leave.leaverequest.updated",
        "leave.leaverequest.updated",
    ]
    assert events[2].changes["status"] == [RequestStatus.SUBMITTED, RequestStatus.APPROVED]
