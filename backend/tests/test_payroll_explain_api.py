"""N-04-T24 — API ``GET /payroll/runs/<run>/lines/<line>/explain`` returns the calculation trace.

Acceptance (integration): the trace is returned — every formula variable with its value, formula
reference and edition, grouped by step — with permission ``payroll.runs.view`` and feature
``payroll.core.read``. Also: a line not calculated (no tables) and a run never calculated say so;
a stale run is flagged; 403 without the permission, 402 without Payroll, 404 for another
organisation's run or a line of another run; the tenant sweep (tests/test_payroll_runs_api.py) and
the OpenAPI document.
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
from numo9.payroll.models import PayrollEdition, PayRunLine
from numo9.payroll.population import create_regular_run
from numo9.payroll.statutory.orchestrator import calculate_run
from numo9.people import td1
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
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


def team_of(org: Organisation) -> dict[str, Any]:
    """The first organisation gets the payroll team; another one an owner and a payroll user of
    its own (unique e-mails)."""
    if not User.objects.filter(email="dana@mapleandpine.ca").exists():
        return payroll_team(org)
    n = Organisation.objects.count()
    team = {}
    for key, role in (("dana", "payroll"), ("omar", "owner")):
        team[key] = User.objects.create_user(f"{key}{n}@elsewhere.ca", name=f"{key} {n}")
        OrganisationMember.objects.create(organisation=org, user=team[key], role=role)
    return team


def setup(calculate: bool = True) -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    team = team_of(org)
    sched = schedule(org)
    employee(org, sched, "Maya", "Chen", date_of_birth=dt.date(1990, 3, 15))
    run = create_regular_run(sched, *PERIOD, user=team["dana"])
    if calculate:
        run = calculate_run(run)
    with org_context(org):
        line = PayRunLine.objects.get(run=run)
    url = f"/api/v1/o/{org.public_id}/payroll/runs/{run.public_id}/lines/{line.public_id}/explain"
    return {"org": org, "run": run, "line": line, "url": url, **team}


def test_explain_returns_the_trace() -> None:
    load_editions()
    ctx = setup()
    answer = browser(ctx["dana"]).get(ctx["url"])
    assert answer.status_code == 200, answer.content
    body = answer.json()
    july = PayrollEdition.objects.get(name="T4127 July 2026")
    assert body["status"] == "calculated" and body["reason"] is None
    assert body["edition"] == {"id": str(july.public_id), "name": "T4127 July 2026"}
    assert body["worker"]["name"] == "Maya Chen" and body["province"] == "ON"
    assert body["run"]["number"] == ctx["run"].number and body["run"]["stale"] is False
    items = {(i["kind"], i["code"]): i["amount"] for i in body["items"]}
    assert items[("statutory", "cpp")] == "147.61" and items[("statutory", "ei")] == "42.63"
    assert items[("statutory", "federal_tax")] == "264.93"
    assert ("employer", "ei_employer") in items
    steps = [s["step"] for s in body["steps"]]
    assert steps == ["cpp", "cpp2", "ei", "federal", "provincial"]
    cpp = {e["variable"]: e for e in body["steps"][0]["entries"]}
    assert cpp["C"]["value"] == "147.61" and cpp["C"]["type"] == "decimal"
    assert cpp["C"]["formula"].startswith("T4127 Option 1")
    assert cpp["C"]["edition"] == "T4127 July 2026"
    assert cpp["exemption"]["value"] == "134.61"
    federal = {e["variable"]: e for e in body["steps"][3]["entries"]}
    assert {"A", "K1", "K2", "K4", "T3", "T1"} <= federal.keys()
    assert body["results"]["federal"]["per_period"] == "264.93"
    assert body["results"]["contributions"]["plan"] == "CPP"
    assert body["inputs"]["periods"] == 26 and body["inputs"]["province"] == "ON"
    assert "people.td1.missing" in body["warnings"]


def test_not_calculated_and_never_calculated_lines_say_so() -> None:
    constants_module.clear_cache()
    ctx = setup()  # no tables loaded: the engine leaves the line uncalculated
    body = browser(ctx["dana"]).get(ctx["url"]).json()
    assert body["status"] == "not_calculated"
    assert body["reason"] == "payroll.calc.no_edition" and body["steps"] == []
    fresh = setup(calculate=False)
    assert browser(fresh["dana"]).get(fresh["url"]).json()["status"] == "never_calculated"


def test_stale_run_is_flagged() -> None:
    from numo9.payroll.runs import add_item

    load_editions()
    ctx = setup()
    with org_context(ctx["org"]):
        add_item(ctx["line"], kind="earning", code="bonus", amount=D("50.00"))
    body = browser(ctx["dana"]).get(ctx["url"]).json()
    assert body["run"]["stale"] is True and body["status"] == "calculated"


def test_402_without_the_payroll_product() -> None:
    from tests.entitlement_helpers import package, subscribe

    ctx = setup(calculate=False)
    subscribe(ctx["org"], package("accounting_only", ["accounting"]))  # before any request
    refused = browser(ctx["dana"]).get(ctx["url"])
    assert refused.status_code == 402 and refused.json()["feature"] == "payroll.core.read"


def test_permission_and_tenancy() -> None:
    load_editions()
    ctx = setup()
    clerk = User.objects.create_user("clerk@mapleandpine.ca", name="Clerk")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="employee")
    assert browser(clerk).get(ctx["url"]).status_code == 403
    # A line of another run (another organisation's) → 404, both ways.
    other = setup()
    mixed = ctx["url"].replace(str(ctx["line"].public_id), str(other["line"].public_id))
    assert browser(ctx["dana"]).get(mixed).status_code == 404
    assert browser(other["omar"]).get(ctx["url"]).status_code == 404
    # A line of another run of the same organisation → 404.
    from numo9.payroll.offcycle import create_off_cycle_run

    with org_context(ctx["org"]):
        worker = ctx["line"].worker
    bonus = create_off_cycle_run(ctx["org"], "bonus", dt.date(2026, 12, 18), workers=[worker])
    with org_context(ctx["org"]):
        bonus_line = PayRunLine.objects.get(run=bonus)
    same_org = ctx["url"].replace(str(ctx["line"].public_id), str(bonus_line.public_id))
    assert browser(ctx["dana"]).get(same_org).status_code == 404


def test_openapi_documents_the_route() -> None:
    ctx = setup(calculate=False)
    paths = browser(ctx["omar"]).get("/api/schema/", {"format": "json"}).json()["paths"]
    assert "/api/v1/o/{org}/payroll/runs/{run_public_id}/lines/{public_id}/explain" in paths


def test_maxima_reached_with_their_amounts() -> None:
    """N-04-T25 — a high earner reaches the CPP, CPP2 and EI maxima on one run: the explanation
    names each maximum with the amount the formula applied and the pay date's year."""
    load_editions()
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    team = team_of(org)
    sched = schedule(org)
    employee(
        org,
        sched,
        "Maya",
        "Chen",
        date_of_birth=dt.date(1990, 3, 15),
        annual_salary=D("5000000.00"),
    )
    run = calculate_run(create_regular_run(sched, *PERIOD, user=team["dana"]))
    with org_context(org):
        line = PayRunLine.objects.get(run=run)
    url = f"/api/v1/o/{org.public_id}/payroll/runs/{run.public_id}/lines/{line.public_id}/explain"
    body = browser(team["dana"]).get(url).json()
    assert body["maxima_reached"] == ["cpp", "cpp2", "ei"]
    found = {row["code"]: row for row in body["maxima"]}
    assert list(found) == ["cpp", "cpp2", "ei"]
    assert found["cpp"] == {
        "code": "cpp",
        "label": "CPP",
        "year": 2026,
        "maximum": "4230.45",
        "deducted": "4230.45",
    }
    assert found["cpp2"]["maximum"] == "416.00" and found["cpp2"]["deducted"] == "416.00"
    assert found["ei"]["maximum"] == "1123.07" and found["ei"]["deducted"] == "1123.07"


def test_maxima_helper_reads_the_stored_trace() -> None:
    """``review.maxima`` — EI / QPIP maxima are YTD + room when no ``max`` entry; nothing reached
    or no calculation → []."""
    from numo9.payroll.review import maxima

    assert maxima(None) == [] and maxima({"contributions": {"maxima_reached": []}}) == []
    trace = {
        "inputs": {"pay_date": "2026-12-11", "ytd": {"qpip": "400.00"}},
        "contributions": {"maxima_reached": ["qpip"]},
        "items": [["statutory", "qpip", "42.90"]],
        "trace": {"entries": [{"step": "qpip", "variable": "room", "value": "42.90"}]},
    }
    assert maxima(trace) == [
        {"code": "qpip", "label": "QPIP", "year": 2026, "maximum": "442.90", "deducted": "42.90"}
    ]
