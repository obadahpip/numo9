"""The review step of the pay-run wizard reads ``GET /payroll/runs/<id>/lines``.

N-04-T26 — each line carries ``statutory``: the calculation status, the maxima reached on the run
(with the amount and year, for the "CPP max reached" badge) and the warning codes.
"""

from __future__ import annotations

import datetime as dt
import io
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import call_command
from django.test import Client

from numo9.accounts.models import User
from numo9.payroll import constants as constants_module
from numo9.payroll.population import create_regular_run
from numo9.payroll.statutory.orchestrator import calculate_run
from numo9.people import td1
from numo9.tenancy.models import Organisation
from tests.payroll_run_helpers import PERIOD, employee, payroll_team, schedule

pytestmark = pytest.mark.django_db
D = Decimal


def load_editions() -> None:
    constants_module.clear_cache()
    td1.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


def setup() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    team = payroll_team(org)
    sched = schedule(org)
    born = dt.date(1990, 3, 15)
    employee(org, sched, "Maya", "Chen", date_of_birth=born, annual_salary=D("5000000.00"))
    employee(org, sched, "Omar", "Haddad", date_of_birth=born)
    return {"org": org, "sched": sched, **team}


def lines_url(org: Organisation, run: Any) -> str:
    return f"/api/v1/o/{org.public_id}/payroll/runs/{run.public_id}/lines"


def test_grid_lines_carry_the_statutory_summary() -> None:
    load_editions()
    ctx = setup()
    run = create_regular_run(ctx["sched"], *PERIOD, user=ctx["dana"])
    before = browser(ctx["dana"]).get(lines_url(ctx["org"], run)).json()
    assert {line["statutory"]["status"] for line in before["lines"]} == {"never_calculated"}
    run = calculate_run(run)
    body = browser(ctx["dana"]).get(lines_url(ctx["org"], run)).json()
    by_name = {line["worker"]["name"]: line["statutory"] for line in body["lines"]}
    maya, omar = by_name["Maya Chen"], by_name["Omar Haddad"]
    assert maya["status"] == "calculated" and omar["status"] == "calculated"
    assert [m["code"] for m in maya["maxima"]] == ["cpp", "cpp2", "ei"]
    assert maya["maxima"][0] == {
        "code": "cpp",
        "label": "CPP",
        "year": 2026,
        "maximum": "4230.45",
        "deducted": "4230.45",
    }
    assert omar["maxima"] == []
    assert "people.td1.missing" in omar["warnings"]


# ---- N-02-T17: the variance panel (?review=1) ---------------------------------------------------


def salary_line(pay_run: Any, person: Any, amount: str) -> Any:
    from tests.payroll_run_helpers import line

    return line(pay_run, person, [("earning", "salary", amount)])


def person(org: Organisation, first: str, last: str, **fields: Any) -> Any:
    from tests.people_helpers import worker

    return worker(
        org,
        legal_first_name=first,
        legal_last_name=last,
        email=f"{first.lower()}.{last.lower()}@mapleandpine.ca",
        **fields,
    )


def variance_setup() -> dict[str, Any]:
    from numo9.payroll.models import PayRun
    from tests.payroll_run_helpers import run as make_run

    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    team = payroll_team(org)
    sched = schedule(org)
    people = {
        "maya": person(org, "Maya", "Chen"),
        "priya": person(org, "Priya", "Nair"),
        "omar": person(org, "Omar", "Haddad"),
        "gigi": person(org, "Gigi", "Okafor", hire_date=dt.date(2026, 11, 25)),
        "ryan": person(org, "Ryan", "O'Connor", termination_date=dt.date(2026, 11, 20)),
        "liam": person(org, "Liam", "Roy"),
        "ana": person(org, "Ana", "Silva", termination_date=dt.date(2026, 12, 1)),
    }
    older = make_run(
        org,
        sched,
        period_start=dt.date(2026, 10, 25),
        period_end=dt.date(2026, 11, 7),
        pay_date=dt.date(2026, 11, 13),
    )
    salary_line(older, people["maya"], "9999.00")
    last = make_run(
        org,
        sched,
        period_start=dt.date(2026, 11, 8),
        period_end=dt.date(2026, 11, 21),
        pay_date=dt.date(2026, 11, 27),
    )
    for key, amount in (
        ("maya", "2000.00"),
        ("priya", "1213.07"),
        ("omar", "1500.00"),
        ("ryan", "1402.20"),
        ("liam", "1800.00"),
        ("ana", "1600.00"),
    ):
        salary_line(last, people[key], amount)
    PayRun._base_manager.filter(pk__in=[older.pk, last.pk]).update(status="approved")
    this = make_run(org, sched)  # period 25, Nov 22 – Dec 5, paid Dec 11 (draft)
    lines = {}
    for key, amount in (
        ("maya", "2050.00"),
        ("priya", "1472.61"),
        ("omar", "1200.00"),
        ("gigi", "1198.40"),
        ("ana", "1600.00"),
    ):
        lines[key] = salary_line(this, people[key], amount)
    return {"org": org, "team": team, "last": last, "run": this, "lines": lines, "sched": sched}


def test_variance_panel_against_the_last_run() -> None:
    ctx = variance_setup()
    url = lines_url(ctx["org"], ctx["run"])
    plain = browser(ctx["team"]["dana"]).get(url).json()
    assert "review" not in plain
    body = browser(ctx["team"]["dana"]).get(url, {"review": "1"}).json()
    review = body["review"]
    assert review["threshold"] == "15"
    previous = review["previous"]
    assert previous["number"] == ctx["last"].number and previous["pay_date"] == "2026-11-27"
    assert previous["totals"]["net"] == "9515.27" and previous["status"] == "approved"
    # This run 7,521.01 vs 9,515.27 → −21.0 %.
    assert previous["net_change"] == "-21.0" and previous["gross_change"] == "-21.0"
    rows = {key: review["lines"][str(line.public_id)] for key, line in ctx["lines"].items()}
    assert rows["maya"] == {
        "previous": {"gross": "2000.00", "net": "2000.00"},
        "net_change": "2.5",
        "gross_change": "2.5",
        "flags": [],
    }
    assert rows["priya"]["flags"] == ["variance"] and rows["priya"]["net_change"] == "21.4"
    assert rows["omar"]["flags"] == ["variance"] and rows["omar"]["net_change"] == "-20.0"
    assert rows["gigi"] == {
        "previous": None,
        "net_change": None,
        "gross_change": None,
        "flags": ["new"],
    }
    assert rows["ana"]["flags"] == ["leaving"]
    assert review["departed"] == [
        {
            "worker": {"id": review["departed"][0]["worker"]["id"], "name": "Liam Roy"},
            "previous_net": "1800.00",
            "terminated": None,
        },
        {
            "worker": {"id": review["departed"][1]["worker"]["id"], "name": "Ryan O'Connor"},
            "previous_net": "1402.20",
            "terminated": "2026-11-20",
        },
    ]
    assert review["flagged"] == 6  # Priya, Omar, Gigi, Ana + Liam and Ryan


def test_no_last_run_and_off_cycle_runs() -> None:
    from numo9.payroll.models import PayRun
    from numo9.payroll.review import previous_run as found_previous
    from numo9.tenancy.context import org_context
    from tests.payroll_run_helpers import run as make_run

    def previous_run(pay_run: Any) -> Any:
        with org_context(pay_run.organisation):
            return found_previous(pay_run)

    ctx = variance_setup()
    # The last run voided / waiting for approval doesn't count: the older posted one does.
    PayRun._base_manager.filter(pk=ctx["last"].pk).update(status="submitted")
    assert previous_run(ctx["run"]).pay_date == dt.date(2026, 11, 13)
    PayRun._base_manager.filter(pk=ctx["last"].pk).update(status="voided")
    assert previous_run(ctx["run"]).pay_date == dt.date(2026, 11, 13)
    # The first run of a schedule: nothing to compare; only hires in the period are new.
    org = Organisation.objects.create(name="North Shore Bakery")
    team = payroll_team_other(org)
    first = make_run(org, schedule(org))
    hired = person(org, "Zoe", "Lam", hire_date=dt.date(2026, 11, 30))
    old = person(org, "Ben", "Roy")
    salary_line(first, hired, "1000.00")
    salary_line(first, old, "1000.00")
    review = browser(team).get(lines_url(org, first), {"review": "1"}).json()["review"]
    assert review["previous"] is None and review["departed"] == []
    assert sorted(r["flags"] for r in review["lines"].values()) == [[], ["new"]]
    # An off-cycle run has no last run.
    bonus = make_run(org, None, run_type="bonus", tax_method="bonus")
    assert previous_run(bonus) is None


def payroll_team_other(org: Organisation) -> User:
    from numo9.tenancy.models import OrganisationMember

    user = User.objects.create_user("payroll@northshore.ca", name="Pat Payroll")
    OrganisationMember.objects.create(organisation=org, user=user, role="payroll")
    return user
