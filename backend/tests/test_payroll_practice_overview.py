"""N-10-T03 — cross-organisation "payroll due" over the assigned organisations only.

Acceptance: an unassigned organisation never appears (unit + property). A practice payroll
specialist sees, for each organisation assigned to them (directly or through a practice group),
the next pay of each schedule — overdue, due within 14 days or upcoming, with its regular run —
the next remittance due, and open off-cycle runs; most urgent first. Unassigned clients, inactive
assignments, other practices' clients, organisations they only belong to as a member, organisations
without Payroll in their package and those where they lack ``payroll.runs.view`` never appear.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import transaction
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.payroll import practice_access as access
from numo9.payroll.models import PaySchedule
from numo9.payroll.practice_overview import (
    DUE,
    NO_SCHEDULE,
    OVERDUE,
    UPCOMING,
    organisations_for,
    payroll_overview,
)
from numo9.tenancy.models import (
    OrganisationMember,
    OrganisationRole,
    PracticeAssignment,
    PracticeRole,
)
from numo9.workspace.groups import add_organisation, assign_staff, create_group
from tests.entitlement_helpers import package, subscribe
from tests.payroll_run_helpers import run, schedule
from tests.workspace_helpers import client_org, member, practice, user

pytestmark = pytest.mark.django_db

TODAY = dt.date(2026, 12, 6)  # a Sunday


def _created(sched: PaySchedule, day: dt.date) -> None:
    """Pretend the schedule exists since ``day`` (overdue pay dates count from then)."""
    stamp = dt.datetime.combine(day, dt.time(9), tzinfo=dt.UTC)
    PaySchedule._base_manager.filter(pk=sched.pk).update(created_at=stamp)
    sched.refresh_from_db()


def _remittance_due(org: Any, amount: str) -> Any:
    from numo9.remittances.apps import _sweep_remittance
    from numo9.remittances.models import Remittance

    remittance = _sweep_remittance(org)  # November 2026, due Tue Dec 15 2026
    Remittance._base_manager.filter(pk=remittance.pk).update(amount=Decimal(amount))
    return remittance


def _row(w: dict[str, Any], org: Any) -> Any:
    return next(r for r in payroll_overview(w["priya"], w["firm"], TODAY) if r.organisation == org)


def _world() -> dict[str, Any]:
    firm = practice("Northfield CPA LLP")
    priya_user = user("priya@northfieldcpa.ca", name="Priya Nair")
    priya = member(firm, priya_user, role=PracticeRole.PAYROLL_SPECIALIST)
    maple = client_org(firm, "Maple & Pine Supply Co.", staff=[priya])
    birch = client_org(firm, "Birch Holdings Inc.", staff=[priya])
    harbour = client_org(firm, "Harbour Café Ltd.", staff=[priya])
    cedar = client_org(firm, "Cedar Ridge Landscaping", staff=[priya])
    # Never shown to Priya:
    unassigned = client_org(firm, "Unassigned Client Ltd.")
    schedule(unassigned)
    inactive = client_org(firm, "Former Client Inc.", staff=[priya], active=False)
    schedule(inactive)
    elsewhere = client_org(practice("Other CPA"), "Other Firm's Client")
    schedule(elsewhere)
    own = client_org(None, "Priya's Own Business", owner=priya_user)
    schedule(own)

    # Maple: bi-weekly, period Nov 22 – Dec 5 paid Fri Dec 11 (due in 5 days), no run yet;
    # November remittance 14,212.30 due Tue Dec 15.
    _created(schedule(maple), dt.date(2026, 12, 1))
    _remittance_due(maple, "14212.30")
    # Birch: same schedule, its run submitted (awaiting approval).
    birch_sched = schedule(birch)
    _created(birch_sched, dt.date(2026, 12, 1))
    birch_run = run(birch, birch_sched, status="submitted")
    # Harbour: weekly, Nov 22–28 paid Fri Dec 4 (2 days late) — schedule since Dec 1.
    weekly = schedule(harbour, name="Weekly", frequency="weekly")
    _created(weekly, dt.date(2026, 12, 1))
    return {
        "firm": firm,
        "priya": priya_user,
        "member": priya,
        "maple": maple,
        "birch": birch,
        "birch_run": birch_run,
        "harbour": harbour,
        "cedar": cedar,
        "never": [unassigned, inactive, elsewhere, own],
    }


def test_rows_for_the_assigned_organisations_most_urgent_first() -> None:
    w = _world()
    rows = payroll_overview(w["priya"], w["firm"], TODAY)
    names = [r.organisation.name for r in rows]
    assert names == [
        "Harbour Café Ltd.",  # overdue
        "Birch Holdings Inc.",  # awaiting approval
        "Maple & Pine Supply Co.",  # due in 5 days
        "Cedar Ridge Landscaping",  # no pay schedule
    ]
    by_name = {r.organisation.name: r for r in rows}

    harbour = by_name["Harbour Café Ltd."]
    assert harbour.state == OVERDUE and harbour.payroll_due
    assert harbour.next is not None
    assert harbour.next.pay_date == dt.date(2026, 12, 4)
    assert (harbour.next.period_start, harbour.next.period_end) == (
        dt.date(2026, 11, 22),
        dt.date(2026, 11, 28),
    )
    assert harbour.next.run is None

    birch = by_name["Birch Holdings Inc."]
    assert birch.state == DUE and birch.awaiting_approval
    assert birch.next is not None and birch.next.run == {
        "id": str(w["birch_run"].public_id),
        "number": w["birch_run"].number,
        "status": "submitted",
    }

    maple = by_name["Maple & Pine Supply Co."]
    assert maple.state == DUE
    assert maple.next is not None and maple.next.pay_date == dt.date(2026, 12, 11)
    assert maple.remittance is not None
    assert maple.remittance["due_date"] == dt.date(2026, 12, 15)
    assert maple.remittance["amount"] == Decimal("14212.30")
    assert maple.remittance_due and maple.due

    cedar = by_name["Cedar Ridge Landscaping"]
    assert cedar.state == NO_SCHEDULE and not cedar.due


def test_posted_period_moves_on_to_the_next_pay() -> None:
    from numo9.payroll.posting import post
    from tests.payroll_run_helpers import approved_run, chart_org, payroll_team

    w = _world()
    org = chart_org("Posted Payroll Co.")
    PracticeAssignment.objects.create(practice=w["firm"], organisation=org).assigned_staff.add(
        w["member"]
    )
    team = payroll_team(org)
    approved = approved_run(org, team)
    assert approved.schedule is not None
    _created(approved.schedule, dt.date(2026, 12, 1))
    before = next(
        r for r in payroll_overview(w["priya"], w["firm"], TODAY) if r.organisation == org
    )
    assert before.next is not None and before.next.run is not None
    assert before.next.run["status"] == "approved" and before.state == DUE
    post(approved, team["dana"])
    row = _row(w, org)
    # The next period (Dec 6 – 19) pays Fri Dec 25 (Thu Dec 24 with the Ontario holiday calendar
    # loaded) — more than 14 days out.
    assert row.next is not None
    assert (row.next.period_start, row.next.period_end) == (
        dt.date(2026, 12, 6),
        dt.date(2026, 12, 19),
    )
    assert row.next.pay_date in (dt.date(2026, 12, 24), dt.date(2026, 12, 25))
    assert row.next.state == UPCOMING and row.next.run is None
    assert row.payroll_due is False


def test_unassigned_inactive_foreign_and_member_only_organisations_never_appear() -> None:
    w = _world()
    shown = {o.pk for o in organisations_for(w["priya"], w["firm"])}
    assert shown == {w[k].pk for k in ("maple", "birch", "harbour", "cedar")}
    assert not shown & {o.pk for o in w["never"]}


def test_revocations_drop_the_organisation_at_once() -> None:
    w = _world()
    PracticeAssignment.objects.filter(organisation=w["maple"]).update(active=False)
    assignment = PracticeAssignment.objects.get(organisation=w["birch"])
    assignment.assigned_staff.remove(w["member"])
    names = {r.organisation.name for r in payroll_overview(w["priya"], w["firm"], TODAY)}
    assert names == {"Harbour Café Ltd.", "Cedar Ridge Landscaping"}
    from numo9.staff import members

    members.suspend(w["member"])
    assert payroll_overview(w["priya"], w["firm"], TODAY) == []


def test_group_assignment_and_practice_admin_reach() -> None:
    w = _world()
    tom_user = user("tom@northfieldcpa.ca", name="Tom Becker")
    tom = member(w["firm"], tom_user, role=PracticeRole.PAYROLL_SPECIALIST)
    group = create_group(w["firm"], "Retail clients")
    add_organisation(group, w["maple"])
    assign_staff(group, tom, role=PracticeRole.PAYROLL_SPECIALIST)
    assert [o.name for o in organisations_for(tom_user, w["firm"])] == ["Maple & Pine Supply Co."]
    ada = user("ada@northfieldcpa.ca", name="Ada Admin")
    member(w["firm"], ada, role=PracticeRole.PRACTICE_ADMIN)
    names = {o.name for o in organisations_for(ada, w["firm"])}
    assert names == {
        "Maple & Pine Supply Co.",
        "Birch Holdings Inc.",
        "Harbour Café Ltd.",
        "Cedar Ridge Landscaping",
        "Unassigned Client Ltd.",
    }
    # "My organisations" for the practice admin: none assigned to her.
    assert organisations_for(ada, w["firm"], mine=True) == []
    # Not a member of the practice → nothing (even the owner of an organisation).
    outsider = user("someone@else.ca")
    OrganisationMember.objects.create(
        organisation=w["maple"], user=outsider, role=OrganisationRole.OWNER
    )
    assert organisations_for(outsider, w["firm"]) == []


def test_without_payroll_view_or_payroll_package_the_organisation_is_left_out() -> None:
    w = _world()
    access.set_access(w["maple"], granted=[], withheld=["payroll.runs.view"])
    subscribe(w["birch"], package("accounting_only", ["accounting"]))
    names = {o.name for o in organisations_for(w["priya"], w["firm"])}
    assert names == {"Harbour Café Ltd.", "Cedar Ridge Landscaping"}
    # An accountant assigned to Harbour sees it (the books include payroll, read-only reports).
    sam_user = user("sam@northfieldcpa.ca", name="Sam Patel")
    sam = member(w["firm"], sam_user, role=PracticeRole.READ_ONLY)
    PracticeAssignment.objects.get(organisation=w["harbour"]).assigned_staff.add(sam)
    assert [o.name for o in organisations_for(sam_user, w["firm"])] == ["Harbour Café Ltd."]


def test_open_off_cycle_runs_are_counted() -> None:
    w = _world()
    run(w["cedar"], None, run_type="bonus", pay_date=dt.date(2026, 12, 18))
    row = next(
        r for r in payroll_overview(w["priya"], w["firm"], TODAY) if r.organisation == w["cedar"]
    )
    assert row.open_off_cycle == 1


# ---- property: an unassigned organisation never appears ---------------------------------------

PROPERTY = settings(
    max_examples=25,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)

#: How each organisation relates to the specialist.
LINKS = ["assigned", "unassigned", "inactive", "group", "other_practice", "member_only"]


class _Rollback(Exception):
    """Undo each example."""


@PROPERTY
@given(links=st.lists(st.sampled_from(LINKS), min_size=1, max_size=6))
def test_property_only_assigned_organisations_appear(links: list[str]) -> None:
    try:
        with transaction.atomic():
            firm = practice("Northfield CPA LLP")
            other_firm = practice("Other CPA")
            person = user("prop@northfieldcpa.ca", name="Prop")
            specialist = member(firm, person, role=PracticeRole.PAYROLL_SPECIALIST)
            group = create_group(firm, "Group")
            expected: set[int] = set()
            for i, link in enumerate(links):
                name = f"Org {i} {link}"
                if link == "assigned":
                    org = client_org(firm, name, staff=[specialist])
                    expected.add(org.pk)
                elif link == "unassigned":
                    org = client_org(firm, name)
                elif link == "inactive":
                    org = client_org(firm, name, staff=[specialist], active=False)
                elif link == "group":
                    org = client_org(firm, name)
                    add_organisation(group, org)
                    expected.add(org.pk)
                elif link == "other_practice":
                    org = client_org(other_firm, name)
                else:
                    org = client_org(None, name, owner=person)
                schedule(org)
            assign_staff(group, specialist, role=PracticeRole.PAYROLL_SPECIALIST)
            shown = {r.organisation.pk for r in payroll_overview(person, firm, TODAY)}
            assert shown == expected
            raise _Rollback
    except _Rollback:
        pass
