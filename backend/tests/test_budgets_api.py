"""K-04-T05 — API /api/v1/o/<org>/budgets + XLSX import / export.

Acceptance: round trip equals — a budget exported to XLSX and imported into another budget gives
the same grid, cell for cell. Also: create / copy / approve / reopen / archive / delete, the grid
read and replace with every problem reported and nothing written, the locked (non-draft) budget,
the fill preview, the import dry run with file row numbers, the budget lines behind a figure,
permissions, the 402 without Accounting, 404 for another organisation (tenant sweep), audit and
the OpenAPI schema.
"""

from __future__ import annotations

import io
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from rest_framework.test import APIClient

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.budgets.models import Budget, BudgetLine
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.budget_helpers import budget, chart, line
from tests.entitlement_helpers import package, subscribe
from tests.journal_helpers import people
from tests.project_helpers import project

pytestmark = pytest.mark.django_db
TWELVE = ["1000.00"] * 12


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    who = people(org)
    accounts = chart(org)
    return {
        "org": org,
        "client": browser(who["owner"]),
        "base": f"/api/v1/o/{org.public_id}/budgets",
        "reno": project(org),
        **accounts,
        **who,
    }


def call(client: Client, method: str, url: str, data: Any = None, **query: Any) -> Any:
    if method == "get":
        return client.get(url, query)
    return getattr(client, method)(url, data or {}, content_type="application/json")


def _grid_rows() -> list[dict[str, Any]]:
    return [
        {"account": "4000", "project": "", "amounts": ["10000"] * 12},
        {"account": "4000", "project": "RENO-24", "amounts": ["0", "0", "2,000.50"]},
        {"account": "5100", "amounts": TWELVE},
        {"account": "6100", "amounts": ["2500"] * 6 + ["2600.25"] * 6},
    ]


def test_create_save_grid_and_read_it_back(ctx: dict[str, Any]) -> None:
    c, base = ctx["client"], ctx["base"]
    made = call(c, "post", base, {"name": "FY2026 operating", "fiscal_year": 2026})
    assert made.status_code == 201, made.content
    body = made.json()
    assert (body["version"], body["book"], body["status"], body["editable"]) == (
        "original",
        "accounting",
        "draft",
        True,
    )
    assert len(body["months"]) == 12 and body["months"][0] == "2026-01-01"
    url = f"{base}/{body['id']}/grid"
    saved = call(c, "put", url, {"rows": _grid_rows()})
    assert saved.status_code == 200, saved.content
    grid = saved.json()
    assert [
        (r["account"]["code"], r["project"] and r["project"]["code"]) for r in grid["rows"]
    ] == [
        ("4000", None),
        ("4000", "RENO-24"),
        ("5100", None),
        ("6100", None),
    ]
    assert grid["rows"][1]["amounts"][2] == "2000.50" and grid["rows"][1]["total"] == "2000.50"
    assert grid["totals"]["revenue_total"] == "122000.50"
    assert grid["totals"]["expenses_total"] == "42601.50"
    assert grid["totals"]["net_total"] == "79399.00"
    with org_context(ctx["org"]):
        assert BudgetLine.objects.count() == 12 + 1 + 12 + 12  # zero months make no line
    assert call(c, "get", url).json()["rows"] == grid["rows"]
    listed = call(c, "get", base).json()["results"]
    assert listed[0]["total"] == "164602.00"
    # replace: a row left out is removed
    call(c, "put", url, {"rows": _grid_rows()[:1]})
    with org_context(ctx["org"]):
        assert BudgetLine.objects.count() == 12
    with org_context(ctx["org"]):
        assert AuditEvent.objects.filter(action="budgets.budget.lines_saved").count() == 2


def test_grid_problems_are_all_reported_and_nothing_is_written(ctx: dict[str, Any]) -> None:
    made = budget(ctx["org"])
    url = f"{ctx['base']}/{made.public_id}/grid"
    refused = call(
        ctx["client"],
        "put",
        url,
        {
            "rows": [
                {"account": "4000", "amounts": TWELVE},
                {"account": "9999", "amounts": TWELVE},
                {"account": "1000", "amounts": TWELVE},
                {"account": "5100", "project": "NOPE", "amounts": TWELVE},
                {"account": "5100", "amounts": ["1.234"]},
                {"account": "4000", "amounts": TWELVE},
                {"account": "6100", "amounts": ["1"] * 13},
            ]
        },
    )
    assert refused.status_code == 400
    body = refused.json()
    assert body["code"] == "budgets.grid.invalid"
    assert [(p["row"], p["code"]) for p in body["problems"]] == [
        (2, "budgets.grid.account"),
        (3, "budgets.line.account_type"),
        (4, "budgets.grid.project"),
        (5, "budgets.grid.amount"),
        (6, "budgets.grid.duplicate"),
        (7, "budgets.grid.months"),
    ]
    with org_context(ctx["org"]):
        assert BudgetLine.objects.count() == 0


def test_approved_budget_is_locked_until_reopened(ctx: dict[str, Any]) -> None:
    c = ctx["client"]
    made = budget(ctx["org"])
    url = f"{ctx['base']}/{made.public_id}"
    assert call(c, "patch", url, {"status": "approved"}).json()["status"] == "approved"
    locked = call(c, "put", f"{url}/grid", {"rows": _grid_rows()})
    assert locked.status_code == 409 and locked.json()["code"] == "budgets.budget.locked"
    assert call(c, "patch", url, {"book": "tax"}).status_code == 400
    assert call(c, "delete", url).status_code == 409
    second = budget(ctx["org"], "Second")
    taken = call(c, "patch", f"{ctx['base']}/{second.public_id}", {"status": "approved"})
    assert taken.status_code == 400 and "already the approved" in taken.json()["status"][0]
    assert call(c, "patch", url, {"status": "draft"}).json()["editable"] is True
    assert call(c, "put", f"{url}/grid", {"rows": _grid_rows()}).status_code == 200
    assert call(c, "patch", url, {"status": "archived"}).status_code == 200
    assert call(c, "get", ctx["base"]).json()["count"] == 1  # archived is hidden by default
    assert call(c, "get", ctx["base"], status="archived").json()["count"] == 1
    assert call(c, "delete", url).status_code == 204


def test_revised_budget_copies_the_original(ctx: dict[str, Any]) -> None:
    original = budget(ctx["org"])
    line(original, ctx["rent"], 1, "2500")
    line(original, ctx["sales"], 3, "900", project=ctx["reno"])
    made = call(
        ctx["client"],
        "post",
        ctx["base"],
        {
            "name": "FY2026 revised",
            "fiscal_year": 2026,
            "version": "revised",
            "copy_from": str(original.public_id),
        },
    )
    assert made.status_code == 201 and made.json()["total"] == "3400.00"


def test_fill_preview_saves_nothing(ctx: dict[str, Any]) -> None:
    made = budget(ctx["org"])
    answer = call(
        ctx["client"],
        "post",
        f"{ctx['base']}/{made.public_id}/fill",
        {"helper": "spread_even", "total": "12000", "rows": [{"account": "6100", "amounts": []}]},
    )
    assert answer.status_code == 200, answer.content
    assert answer.json()["rows"][0]["amounts"] == ["1000.00"] * 12
    percent = call(
        ctx["client"],
        "post",
        f"{ctx['base']}/{made.public_id}/fill",
        {"helper": "percent", "percent": "5", "rows": [{"account": "6100", "amounts": TWELVE}]},
    )
    assert percent.json()["rows"][0]["amounts"] == ["1050.00"] * 12
    with org_context(ctx["org"]):
        assert BudgetLine.objects.count() == 0


def _export(c: Client, base: str, made: Budget) -> bytes:
    response: Any = c.get(f"{base}/{made.public_id}/export")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/vnd.openxmlformats")
    assert "attachment;" in response["Content-Disposition"]
    return b"".join(response.streaming_content) if response.streaming else response.content


def _import(
    c: Client, base: str, made: Budget, data: bytes, apply: bool, name: str = "b.xlsx"
) -> Any:
    upload = SimpleUploadedFile(name, data)
    return c.post(
        f"{base}/{made.public_id}/import", {"file": upload, "apply": "1" if apply else ""}
    )


def test_xlsx_round_trip_equals(ctx: dict[str, Any]) -> None:
    c, base = ctx["client"], ctx["base"]
    source = budget(ctx["org"])
    assert (
        call(c, "put", f"{base}/{source.public_id}/grid", {"rows": _grid_rows()}).status_code == 200
    )
    data = _export(c, base, source)
    target = budget(ctx["org"], "Copy", version="revised")
    dry = _import(c, base, target, data, apply=False)
    assert dry.status_code == 200, dry.content
    assert dry.json() == {
        "rows": 4,
        "lines": 37,
        "total": "164602.00",
        "problems": [],
        "written": False,
    }
    with org_context(ctx["org"]):
        assert BudgetLine.objects.filter(budget=target).count() == 0
    done = _import(c, base, target, data, apply=True)
    assert done.json()["written"] is True
    before = call(c, "get", f"{base}/{source.public_id}/grid").json()
    after = call(c, "get", f"{base}/{target.public_id}/grid").json()
    assert after["rows"] == before["rows"] and after["totals"] == before["totals"]
    # and once more: export of the copy re-imports to the same grid
    again = _export(c, base, target)
    _import(c, base, source, again, apply=True)
    assert call(c, "get", f"{base}/{source.public_id}/grid").json()["rows"] == before["rows"]


def test_import_reports_problems_with_file_rows(ctx: dict[str, Any]) -> None:
    made = budget(ctx["org"])
    csv = (
        b"Account code;Project;2026-01;Feb 2026;Total\n"
        b"4000;;100;200;300\n"
        b"\n"
        b"1000;;5;;5\n"
        b"5100;NOPE;1;;1\n"
    )
    answer = _import(ctx["client"], ctx["base"], made, csv, apply=True, name="budget.csv")
    assert answer.status_code == 200
    body = answer.json()
    assert body["written"] is False
    assert [(p["row"], p["code"]) for p in body["problems"]] == [
        (4, "budgets.line.account_type"),
        (5, "budgets.grid.project"),
    ]
    wrong_month = _import(
        ctx["client"],
        ctx["base"],
        made,
        b"Account code,2027-01\n4000,1\n",
        apply=False,
        name="x.csv",
    )
    assert wrong_month.status_code == 400
    no_account = _import(ctx["client"], ctx["base"], made, b"Name,2026-01\nX,1\n", False, "x.csv")
    assert no_account.status_code == 400
    ok = _import(ctx["client"], ctx["base"], made, b"Account,Jan 2026\n4000,(50)\n", True, "x.csv")
    assert ok.json()["written"] is True and ok.json()["total"] == "-50.00"


def test_lines_behind_a_figure(ctx: dict[str, Any]) -> None:
    made = budget(ctx["org"])
    for month in (1, 2, 3, 4):
        line(made, ctx["sales"], month, "1000")
    line(made, ctx["sales"], 2, "250", project=ctx["reno"])
    url = f"{ctx['base']}/{made.public_id}/lines"
    q1 = call(
        ctx["client"], "get", url, account="4000", **{"from": "2026-01-01", "to": "2026-03-31"}
    )
    assert q1.status_code == 200
    assert (q1.json()["total"], q1.json()["count"]) == ("3250.00", 4)
    none = call(ctx["client"], "get", url, account="4000", project="none", to="2026-03-31")
    assert none.json()["total"] == "3000.00"
    reno = call(ctx["client"], "get", url, account="4000", project="RENO-24")
    assert reno.json()["total"] == "250.00"
    assert call(ctx["client"], "get", url, account="nope").status_code == 400


def test_people_without_the_permission(ctx: dict[str, Any]) -> None:
    clerk = User.objects.create_user("clerk@maple.ca", name="Pat Clerk")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="sales")
    client = browser(clerk)
    assert client.get(ctx["base"]).status_code == 403
    assert call(client, "post", ctx["base"], {"name": "X", "fiscal_year": 2026}).status_code == 403


def test_another_organisations_budget_is_a_404(ctx: dict[str, Any]) -> None:
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    theirs = budget(other, "Theirs")
    url = f"{ctx['base']}/{theirs.public_id}"
    for path in (url, f"{url}/grid", f"{url}/export", f"{url}/lines?account=4000"):
        assert ctx["client"].get(path).status_code == 404


def test_without_accounting_the_402_names_accounting(ctx: dict[str, Any]) -> None:
    api = APIClient()
    api.force_authenticate(ctx["owner"])
    package("starter", ["accounting"], "Starter")
    subscribe(ctx["org"], package("tax_only", ["tax"], "Tax only"))
    response = api.get(ctx["base"])
    assert response.status_code == 402 and response.data["product"] == "accounting"


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in (
        "",
        "/{public_id}",
        "/{public_id}/grid",
        "/{public_id}/fill",
        "/{public_id}/export",
        "/{public_id}/import",
        "/{public_id}/lines",
    ):
        assert f"/api/v1/o/{{org}}/budgets{route}" in paths


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.budgets_sweep_urls")
    assert len(results) == 7
    assert [r.problems for r in results if not r.ok] == []


def test_export_is_a_readable_workbook(ctx: dict[str, Any]) -> None:
    from openpyxl import load_workbook

    made = budget(ctx["org"])
    line(made, ctx["rent"], 1, "2500")
    book = load_workbook(io.BytesIO(_export(ctx["client"], ctx["base"], made)))
    sheet = book["Budget"]
    assert [c.value for c in sheet[1]][:4] == ["Account code", "Account name", "Project", "2026-01"]
    assert sheet["D2"].value == 2500 and sheet["P2"].value == "=SUM(D2:O2)"
    assert book["About"]["B1"].value == "FY2026 operating"
