"""K-10-T08 — export XLSX / PDF (and CSV) of the adjusted trial balance and "Send to working
paper" (the L-03 hook).

Acceptance: export totals = screen (the XLSX, CSV and PDF of reports/adjusted-trial-balance carry
the rows and totals that GET reports/adjusted-tb shows). Also: the report is in the catalogue;
the XLSX totals are =SUM formulas over the rows; the default period and a bad period; Send to
working paper answers 409 until a target is registered, then hands the target the run's report
body (same totals) with book, period and template, and answers 201 with the working paper;
the template list; its permission.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import openpyxl
import pypdf
import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.adjustments import working_paper
from numo9.adjustments.working_paper import (
    TemplateOption,
    WorkingPaperRequest,
    WorkingPaperResult,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.adjustment_helpers import chart, make_adjustment, teardown_postings
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db
D = Decimal
PERIOD = {"date_from": "2026-01-01", "date_to": "2026-12-31"}


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Refined Interiors Inc.")
    who = people(org)
    with org_context(org):
        acc = chart(org)
        teardown_postings(acc)
        make_adjustment(org, [(acc["petty"], "994.17", ""), (acc["shareholder"], "", "994.17")])
        make_adjustment(org, [(acc["prepaid"], "120.00", ""), (acc["fees"], "", "120.00")])
    base = f"/api/v1/o/{org.public_id}/reports"
    return {"org": org, "client": browser(who["owner"]), "base": base, **who}


@pytest.fixture(autouse=True)
def _no_target() -> Iterator[None]:
    # The sheets register the L-03 target at start-up (numo9.sheets.working_paper); these tests
    # control the target themselves and put the registered one back afterwards.
    registered = working_paper._target
    working_paper.unregister_target()
    yield
    working_paper._target = registered


def screen(ctx: dict[str, Any], **query: str) -> dict[str, Any]:
    response = ctx["client"].get(f"{ctx['base']}/adjusted-tb", {**PERIOD, **query})
    assert response.status_code == 200
    data: dict[str, Any] = response.json()
    return data


def export(ctx: dict[str, Any], file: str, **query: str) -> Any:
    return ctx["client"].get(
        f"{ctx['base']}/adjusted-trial-balance/export", {**PERIOD, "file": file, **query}
    )


def test_in_the_catalogue(ctx: dict[str, Any]) -> None:
    catalogue = ctx["client"].get(f"{ctx['base']}").json()
    ids = [r["id"] for group in catalogue["categories"] for r in group["reports"]]
    assert "adjusted_trial_balance" in ids
    tb = screen(ctx)
    assert tb["export_report"] == "adjusted-trial-balance"
    assert tb["working_paper"] == {"available": False}


def test_csv_totals_equal_the_screen(ctx: dict[str, Any]) -> None:
    tb = screen(ctx)
    response = export(ctx, "csv")
    assert response.status_code == 200 and response["Content-Type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
    table = rows[rows.index([]) + 1 :]
    assert table[0][1:] == [
        "Opening debit",
        "Opening credit",
        "Debits",
        "Credits",
        "Closing debit",
        "Closing credit",
        "Adjustments debit",
        "Adjustments credit",
        "Adjusted debit",
        "Adjusted credit",
    ]
    by_label = {line[0]: line[1:] for line in table[1:]}
    assert [D(v or "0") for v in by_label["Total"]] == [D(v) for v in tb["totals"]]
    assert [label.split(" · ")[0] for label in list(by_label)[:-1]] == [
        r["account"]["code"] for r in tb["rows"]
    ]
    for row in tb["rows"]:
        line = by_label[f"{row['account']['code']} · {row['account']['name']}"]
        assert [D(v or "0") for v in line] == [D(v) for v in row["values"]]


def test_xlsx_totals_are_sum_formulas_equal_to_the_screen(ctx: dict[str, Any]) -> None:
    tb = screen(ctx, book="tax")
    response = export(ctx, "xlsx", book="tax")
    assert response.status_code == 200
    sheet = openpyxl.load_workbook(io.BytesIO(response.content)).active
    assert sheet is not None
    cells = [[c.value for c in row] for row in sheet.iter_rows()]
    labels = [row[0] for row in cells]
    total = cells[labels.index("Total")]
    first = labels.index(f"{tb['rows'][0]['account']['code']} · {tb['rows'][0]['account']['name']}")
    body = cells[first : labels.index("Total")]
    for i, expected in enumerate(tb["totals"]):
        formula = total[i + 1]
        assert isinstance(formula, str) and formula.startswith("=SUM(")
        assert sum((D(str(r[i + 1] or 0)) for r in body), D("0")) == D(expected)
    assert "Tax book" in " ".join(str(c[0]) for c in cells[:8])


def test_pdf_shows_the_screen_totals(ctx: dict[str, Any]) -> None:
    response = export(ctx, "pdf")
    assert response.status_code == 200 and response["Content-Type"] == "application/pdf"
    text = "".join(
        page.extract_text() for page in pypdf.PdfReader(io.BytesIO(response.content)).pages
    )
    assert "Adjusted trial balance" in text and "Refined Interiors Inc." in text
    squeezed = "".join(text.split())
    assert "$1,114.17$1,114.17$994.17$994.17" in squeezed  # the totals row of the screen
    assert "5590·BusinessFees&Licenses" in squeezed  # a narrow column may wrap the label


def test_default_period_and_bad_period(ctx: dict[str, Any]) -> None:
    response = ctx["client"].get(f"{ctx['base']}/adjusted-trial-balance/export", {"file": "csv"})
    assert response.status_code == 200
    bad = export(ctx, "csv", date_from="2026-12-31", date_to="2026-01-01")
    assert bad.status_code == 400 and bad.json()["code"] == "reports.param.invalid"


class FakeTarget:
    def __init__(self) -> None:
        self.received: list[WorkingPaperRequest] = []

    def templates(self, organisation: Any) -> list[TemplateOption]:
        return [TemplateOption("lead-adjusted-tb", "Adjusted TB lead sheet")]

    def send(self, request: WorkingPaperRequest) -> WorkingPaperResult:
        self.received.append(request)
        return WorkingPaperResult("wp-1", "Adjusted TB — 2026", "/o/x/accounting/sheets/wp-1")


def test_send_to_working_paper_unavailable_until_l03(ctx: dict[str, Any]) -> None:
    url = f"{ctx['base']}/adjusted-tb/working-paper"
    assert ctx["client"].get(url).json() == {"available": False, "templates": []}
    response = ctx["client"].post(url, {**PERIOD}, content_type="application/json")
    assert response.status_code == 409
    assert response.json()["code"] == "adjustments.working_paper.unavailable"


def test_send_to_working_paper_hands_the_run_to_the_target(ctx: dict[str, Any]) -> None:
    target = FakeTarget()
    working_paper.register_target(target)
    url = f"{ctx['base']}/adjusted-tb/working-paper"
    options = ctx["client"].get(url).json()
    assert options == {
        "available": True,
        "templates": [{"key": "lead-adjusted-tb", "name": "Adjusted TB lead sheet"}],
    }
    assert screen(ctx)["working_paper"] == {"available": True}
    response = ctx["client"].post(
        url,
        {**PERIOD, "book": "accounting", "template": "lead-adjusted-tb"},
        content_type="application/json",
    )
    assert response.status_code == 201
    assert response.json() == {
        "id": "wp-1",
        "name": "Adjusted TB — 2026",
        "url": "/o/x/accounting/sheets/wp-1",
    }
    [request] = target.received
    assert (request.book, request.template, request.organisation) == (
        "accounting",
        "lead-adjusted-tb",
        ctx["org"],
    )
    assert (request.date_from.isoformat(), request.date_to.isoformat()) == (
        PERIOD["date_from"],
        PERIOD["date_to"],
    )
    assert request.user == ctx["owner"]
    assert request.body["report"] == "adjusted_trial_balance"
    assert request.body["header"]["title"] == "Adjusted trial balance"
    assert [D(v or "0") for v in request.body["totals"][0]["values"]] == [
        D(v) for v in screen(ctx)["totals"]
    ]


def test_send_to_working_paper_makes_a_sheet_from_the_l03_lead_schedule(
    ctx: dict[str, Any],
) -> None:
    """The real target (numo9.sheets.working_paper): the built-in lead schedule is offered first
    and is the default; the working paper is a workbook of the run's period and book."""
    from numo9.sheets.models import Workbook
    from numo9.sheets.working_paper import SheetTemplatesTarget

    working_paper.register_target(SheetTemplatesTarget())
    url = f"{ctx['base']}/adjusted-tb/working-paper"
    options = ctx["client"].get(url).json()
    assert options["available"] is True
    assert options["templates"][0]["name"] == "Lead schedule"
    response = ctx["client"].post(url, {**PERIOD, "book": "tax"}, content_type="application/json")
    assert response.status_code == 201, response.json()
    made = response.json()
    with org_context(ctx["org"]):
        workbook = Workbook.objects.get(public_id=made["id"])
    assert made["url"] == f"/o/{ctx['org'].public_id}/accounting/sheets/{workbook.public_id}"
    assert workbook.name == made["name"]
    assert "2026-01-01" in workbook.name and "tax" in workbook.name
    unknown = ctx["client"].post(
        url,
        {**PERIOD, "template": "00000000-0000-0000-0000-000000000000"},
        content_type="application/json",
    )
    assert unknown.status_code == 400
    assert unknown.json()["code"] == "sheets.template.not_found"


def test_working_paper_needs_the_sheets_permission(ctx: dict[str, Any]) -> None:
    working_paper.register_target(FakeTarget())
    clerk = User.objects.create_user("clerk@refined.ca", name="Pat Clerk")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="sales")
    url = f"{ctx['base']}/adjusted-tb/working-paper"
    response = browser(clerk).post(url, {**PERIOD}, content_type="application/json")
    assert response.status_code == 403
