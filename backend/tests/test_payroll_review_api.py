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
