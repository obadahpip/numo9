"""N-05-T06 — payroll register report in the K-01 engine (rows employees, columns items, totals,
department grouping).

Acceptance: the report renders (runner body with header, the reports API, PDF / XLSX / CSV
exports). Also: item columns in stub order, a section and a subtotal per department ("No
department" last), the grand total = Σ lines, an employee paid by two runs of the range on one
row, only runs with their journal (a voided run and its reversal net to zero), department filter,
group_by none, the run found by number, the drill naming the lines and journal, refusals, the
catalogue entry (payroll category, payroll.core.read) and 403 without payroll.runs.view.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.payroll.reversal import reverse
from numo9.reports.engine import ReportError, registry
from numo9.reports.exports import export_report
from numo9.reports.runner import report_body
from numo9.tenancy.context import org_context
from tests.payroll_run_helpers import payroll_team
from tests.payroll_stub_helpers import (
    ER,
    MAYA,
    D,
    E,
    S,
    add_line,
    approve_run,
    new_run,
    posted,
    stub_org,
)
from tests.people_helpers import department, worker

pytestmark = pytest.mark.django_db
DEC_11, DEC_24 = dt.date(2026, 12, 11), dt.date(2026, 12, 24)
TODAY = dt.date(2026, 12, 28)
DANIEL = [
    (E, "salary", "1730.77"),
    (E, "overtime", "86.54"),
    (S, "cpp", "100.13"),
    (S, "ei", "29.62"),
    (S, "federal_tax", "100.00"),
    (S, "provincial_tax", "59.66"),
    (D, "rrsp", "150.00"),
    (ER, "cpp_employer", "100.13"),
    (ER, "ei_employer", "41.47"),
]


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = stub_org()
    team = payroll_team(org)
    ops = department(org, "OPS", "Operations")
    sales = department(org, "SAL", "Sales")
    maya = worker(org, status="active")
    daniel = worker(
        org, legal_first_name="Daniel", legal_last_name="Okafor", email="d@x.ca", status="active"
    )
    aisha = worker(
        org, legal_first_name="Aisha", legal_last_name="Patel", email="a@x.ca", status="active"
    )
    sam = worker(
        org, legal_first_name="Sam", legal_last_name="Roy", email="s@x.ca", status="active"
    )
    first = new_run(org, DEC_11, run_type="correction")
    add_line(first, maya, MAYA, hours="75.00", department=ops)
    add_line(first, daniel, DANIEL, hours="80.00", department=ops)
    add_line(first, aisha, MAYA, hours="75.00", department=sales)
    add_line(first, sam, [(E, "salary", "500.00")])  # no department
    first = posted(first, team)
    second = new_run(org, DEC_24)
    add_line(second, maya, [(E, "bonus", "1000.00"), (S, "federal_tax", "200.00")], department=ops)
    second = posted(second, team)
    return {"org": org, "team": team, "first": first, "second": second, **team}


def run(ctx: dict[str, Any], **params: Any) -> dict[str, Any]:
    return report_body(ctx["org"], registry.get("payroll_register"), params, today=TODAY)


def values(body: dict[str, Any], key: str) -> dict[str, str | None]:
    row = next(r for r in [*body["rows"], *body["totals"]] if r["key"] == key)
    return dict(zip([c["key"] for c in body["columns"]], row["values"], strict=True))


def test_register_of_a_run_by_department(ctx: dict[str, Any]) -> None:
    body = run(ctx, run=ctx["first"].number)
    assert [c["key"] for c in body["columns"]] == [
        "hours",
        "earning:salary",
        "earning:overtime",
        "benefit:group_term_life",
        "statutory:cpp",
        "statutory:ei",
        "statutory:federal_tax",
        "statutory:provincial_tax",
        "deduction:rrsp",
        "employer:cpp_employer",
        "employer:ei_employer",
        "gross",
        "deductions",
        "net",
        "employer",
    ]
    labels = {c["key"]: c["label"] for c in body["columns"]}
    assert labels["statutory:cpp"] == "CPP contributions" and labels["net"] == "Net pay"
    assert [(r["kind"], r["label"]) for r in body["rows"]] == [
        ("section", "Operations (OPS)"),
        ("row", "Maya Chen"),
        ("row", "Daniel Okafor"),
        ("total", "Total Operations (OPS)"),
        ("section", "Sales (SAL)"),
        ("row", "Aisha Patel"),
        ("total", "Total Sales (SAL)"),
        ("section", "No department"),
        ("row", "Sam Roy"),
        ("total", "Total No department"),
    ]
    maya = next(r for r in body["rows"] if r["label"] == "Maya Chen")
    assert values(body, maya["key"])["net"] == "1892.57"
    assert values(body, maya["key"])["hours"] == "75.00"
    ops = values(body, "subtotal:OPS")
    assert (ops["gross"], ops["deductions"], ops["net"], ops["employer"]) == (
        "4432.69",
        "1162.22",
        "3270.47",
        "348.89",
    )
    assert ops["earning:overtime"] == "86.54" and ops["deduction:rrsp"] == "300.00"
    total = values(body, "total")
    with org_context(ctx["org"]):
        lines = list(ctx["first"].lines.all())
    assert Decimal(total["net"] or "0") == sum(line.net for line in lines)
    assert Decimal(total["gross"] or "0") == sum(line.gross for line in lines)
    assert body["totals"][0]["label"] == "Total — 4 employees"
    drill = maya["drill"]
    assert drill["kind"] == "payroll_lines" and len(drill["lines"]) == 1
    assert drill["lines"][0]["run_number"] == ctx["first"].number
    assert drill["lines"][0]["journal_number"] == ctx["first"].journal.number
    assert body["header"]["title"] == "Payroll register"


def test_a_range_of_pay_dates_puts_each_employee_on_one_row(ctx: dict[str, Any]) -> None:
    body = run(ctx, date_from="2026-12-01", date_to="2026-12-31", group_by="none")
    assert [r["kind"] for r in body["rows"]] == ["row"] * 4  # no sections
    maya = next(r for r in body["rows"] if r["label"] == "Maya Chen")
    figures = values(body, maya["key"])
    assert figures["earning:bonus"] == "1000.00" and figures["earning:salary"] == "2615.38"
    assert figures["statutory:federal_tax"] == "454.17"
    assert len(maya["drill"]["lines"]) == 2
    only_ops = run(ctx, date_from="2026-12-01", date_to="2026-12-31", department="ops")
    assert [r["label"] for r in only_ops["rows"] if r["kind"] == "row"] == [
        "Maya Chen",
        "Daniel Okafor",
    ]


def test_only_runs_with_their_journal_count(ctx: dict[str, Any]) -> None:
    org, team = ctx["org"], ctx["team"]
    pending = new_run(org, dt.date(2026, 12, 18))
    add_line(pending, worker(org, email="x@x.ca", legal_first_name="Xi"), [(E, "salary", "99.00")])
    approve_run(pending, team)  # approved, not posted: not in the register
    before = values(run(ctx, date_from="2026-12-01", date_to="2026-12-31"), "total")
    reverse(ctx["second"], ctx["dana"], "Bonus paid twice by mistake")
    after = values(run(ctx, date_from="2026-12-01", date_to="2026-12-31"), "total")
    # the voided run stays (its journal is in the ledger) and its reversal run negates it: the
    # bonus (1,000.00 − 200.00 tax) nets to zero in the range
    assert Decimal(after["net"] or "0") == Decimal(before["net"] or "0") - Decimal("800.00")
    assert Decimal(after["gross"] or "0") == Decimal(before["gross"] or "0") - Decimal("1000.00")
    assert run(ctx, run=pending.number)["rows"] == []  # nothing posted yet


def test_refusals(ctx: dict[str, Any]) -> None:
    with pytest.raises(ReportError) as error:
        run(ctx)
    assert error.value.code == "reports.param.required"
    with pytest.raises(ReportError) as error:
        run(ctx, run="2026-99")
    assert error.value.code == "payroll.register.run"
    with pytest.raises(ReportError):
        run(ctx, date_from="2026-12-31", date_to="2026-12-01")


def test_exports_render(ctx: dict[str, Any]) -> None:
    body = run(ctx, run=ctx["first"].number)
    name, content_type, data = export_report(body, "csv")
    text = data.decode("utf-8-sig")
    assert name.endswith(".csv") and "Maya Chen" in text and "1892.57" in text
    assert "CPP contributions" in text
    name, _ct, data = export_report(body, "xlsx")
    assert name.endswith(".xlsx") and data[:2] == b"PK"
    name, _ct, data = export_report(body, "pdf")
    assert name.endswith(".pdf") and data.startswith(b"%PDF")


def test_through_the_reports_api(ctx: dict[str, Any]) -> None:
    base = f"/api/v1/o/{ctx['org'].public_id}/reports"
    client = Client()
    client.force_login(ctx["dana"])
    response = client.get(f"{base}/payroll-register/run", {"run": ctx["first"].number})
    assert response.status_code == 200
    body = response.json()
    assert (
        body["totals"][0]["values"][-2] == values(run(ctx, run=ctx["first"].number), "total")["net"]
    )
    exported = client.get(
        f"{base}/payroll-register/export", {"run": ctx["first"].number, "file": "csv"}
    )
    assert exported.status_code == 200
    catalogue = client.get(base).json()
    found = [
        r for c in catalogue["categories"] for r in c["reports"] if r["id"] == "payroll_register"
    ]
    assert (
        found and found[0]["feature"] == "payroll.core.read" and found[0]["category"] == "payroll"
    )
    from numo9.accounts.models import User
    from numo9.tenancy.models import OrganisationMember

    employee = User.objects.create_user("emp@mapleandpine.ca", name="Emp")
    OrganisationMember.objects.create(organisation=ctx["org"], user=employee, role="employee")
    outsider = Client()
    outsider.force_login(employee)
    assert outsider.get(f"{base}/payroll-register/run", {"run": "2026-01"}).status_code == 403
