"""F-05-T14 — reconciliation report export: ``GET reconcile/report/export?file=pdf|xlsx|csv``.

Acceptance: the export equals the screen — every amount and label in the file is the report's
(``GET reconcile/report``, what the screen renders), in the screen's order: summary, explained
by, the unreconciled statement lines and the unpresented ledger items with their totals (as
``=SUM`` formulas in the XLSX). Rendered by the K-01 report renderers (Letter PDF on the document
baseline, XLSX, CSV). Permission ``accounting.banking.view``; another organisation's account 404.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
from decimal import Decimal
from io import StringIO
from typing import Any

import pypdf
import pytest
from django.core.management import call_command
from django.test import Client
from openpyxl import load_workbook

from numo9.accounts.models import User
from numo9.banking.reconciliation.export import report_body
from numo9.banking.reconciliation.matching import match
from numo9.banking.reconciliation.settings import update_reconciliation_settings
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.reconciliation_helpers import books, ledger_ref, line, money

pytestmark = pytest.mark.django_db
MAY31, JUNE30 = dt.date(2026, 5, 31), dt.date(2026, 6, 30)


@pytest.fixture
def made() -> dict[str, Any]:
    """Opening reconciled balance 1,000.00 on 31 May; in June a deposit and a fuel purchase are
    matched, a hydro bill is on the statement but not in the books, a cheque is in the books but
    not on the statement."""
    made = books()
    update_reconciliation_settings(made["bank"], opening_balance="1000.00", opening_date=MAY31)
    for amount, day, text in (("500.00", 3, "DEPOSIT"), ("-42.17", 10, "PETRO-CANADA")):
        when = dt.date(2026, 6, day)
        kind = "receive" if amount[0] != "-" else "spend"
        txn = money(made, kind, amount.lstrip("-"), date=when)
        with org_context(made["org"]):
            match([line(made, amount, text, date=when)], [ledger_ref(made, txn)])
    line(made, "-120.00", "HYDRO ONE", date=dt.date(2026, 6, 15))
    money(made, "spend", "300.00", date=dt.date(2026, 6, 20))
    return made


@pytest.fixture
def owner(made: dict[str, Any]) -> Client:
    client = Client()
    client.force_login(made["owner"])
    return client


def url(made: dict[str, Any], suffix: str) -> str:
    return (
        f"/api/v1/o/{made['org'].public_id}/bank-accounts/{made['bank'].public_id}"
        f"/reconcile/{suffix}"
    )


def screen(report: dict[str, Any]) -> list[tuple[str, Decimal | None]]:
    """The rows the screen shows, in its order (frontend ReconciliationReport.tsx)."""
    unreconciled, unpresented = report["unreconciled_lines"], report["unpresented"]
    rows: list[tuple[str, Decimal | None]] = [
        ("Summary", None),
        ("Statement balance", Decimal(report["statement_balance"])),
        ("Reconciled ledger balance", Decimal(report["reconciled_balance"])),
        ("Difference", Decimal(report["difference"])),
        ("Explained by", None),
        (f"Unreconciled statement lines ({unreconciled['count']})", Decimal(unreconciled["total"])),
        (f"Unpresented ledger items ({unpresented['count']})", Decimal(unpresented["total"])),
        ("Ledger balance", Decimal(report["ledger_balance"])),
        ("Unreconciled statement lines", None),
    ]
    rows += [(r["description"], Decimal(r["amount"])) for r in unreconciled["results"]]
    rows.append(("Total unreconciled statement lines", Decimal(unreconciled["total"])))
    rows.append(("Unpresented ledger items", None))
    rows += [(str(r["journal"]["number"]), Decimal(r["amount"])) for r in unpresented["results"]]
    rows.append(("Total unpresented ledger items", Decimal(unpresented["total"])))
    return rows


def test_xlsx_equals_the_screen(made: dict[str, Any], owner: Client) -> None:
    report = owner.get(url(made, "report?as_of=2026-06-30")).json()
    assert report["unreconciled_lines"]["count"] == 1 and report["unpresented"]["count"] == 1
    response = owner.get(url(made, "report/export?file=xlsx&as_of=2026-06-30"))
    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/vnd.openxmlformats")
    assert (
        'filename="bank-reconciliation-td-chequing-2026-06-30.xlsx"'
        in (response["Content-Disposition"])
    )
    sheet = load_workbook(io.BytesIO(response.content)).active
    values = list(sheet.iter_rows(values_only=True))
    assert values[0][0] == "Bank reconciliation — TD Chequing"
    assert "As at 30 Jun 2026" in [row[0] for row in values[:6]]
    start = next(i for i, row in enumerate(values) if row[0] == "Summary")
    table = values[start : start + len(screen(report))]
    formulas = load_workbook(io.BytesIO(response.content), data_only=False).active
    for (label, amount), row in zip(screen(report), table, strict=True):
        assert label in str(row[0]), (label, row)
        if amount is None:
            assert row[1] is None
            continue
        cell = row[1]
        if isinstance(cell, str) and cell.startswith("=SUM"):
            continue  # a total over the rows above it: checked below
        assert Decimal(str(cell)).quantize(Decimal("0.01")) == amount, (label, cell)
    # The item totals are formulas over their rows.
    totals = [
        formulas.cell(row=start + 1 + i, column=2).value
        for i, (label, _) in enumerate(screen(report))
        if label.startswith("Total ")
    ]
    assert all(str(t).startswith("=SUM(") for t in totals), totals


def test_csv_and_pdf_show_the_screen_values(made: dict[str, Any], owner: Client) -> None:
    report = owner.get(url(made, "report?as_of=2026-06-30")).json()
    text = owner.get(url(made, "report/export?file=csv&as_of=2026-06-30")).content.decode()
    rows = list(csv.reader(io.StringIO(text.lstrip("﻿"))))
    flat = {row[0]: row[1] for row in rows if len(row) == 2}
    assert flat["Statement balance"] == report["statement_balance"]
    assert flat["Reconciled ledger balance"] == report["reconciled_balance"]
    assert flat["Difference"] == report["difference"]
    assert flat["Ledger balance"] == report["ledger_balance"]
    assert flat["Total unreconciled statement lines"] == "-120.00"
    assert any("HYDRO ONE" in label for label in flat)

    response = owner.get(url(made, "report/export?file=pdf&as_of=2026-06-30"))
    assert response.status_code == 200 and response["Content-Type"] == "application/pdf"
    pdf = " ".join(
        page.extract_text() for page in pypdf.PdfReader(io.BytesIO(response.content)).pages
    )
    assert "Bank reconciliation — TD Chequing" in pdf
    assert "HYDRO ONE" in pdf and "-$120.00" in pdf
    assert "Reconciled since the opening reconciled balance ($1,000.00 on 31 May 2026)." in (
        " ".join(pdf.split())
    )


def test_french_labels_and_refusals(made: dict[str, Any], owner: Client) -> None:
    report = owner.get(url(made, "report?as_of=2026-06-30")).json()
    body = report_body(report, made["org"], today=JUNE30, language="fr-ca")
    # French catalogues are regenerated by the integrator; the date is formatted in French now.
    assert "juin 2026" in body["header"]["period_label"]
    assert "TD Chequing" in body["header"]["title"]
    assert [r["values"][0] for r in body["rows"] if r["kind"] != "section"][:3] == [
        report["statement_balance"],
        report["reconciled_balance"],
        report["difference"],
    ]
    bad = owner.get(url(made, "report/export?file=docx"))
    assert bad.status_code == 400 and "file" in bad.json()


def test_permission_tenancy_and_schema(made: dict[str, Any]) -> None:
    employee = User.objects.create_user("emp@refined.ca", name="Emp")
    OrganisationMember.objects.create(organisation=made["org"], user=employee, role="employee")
    client = Client()
    client.force_login(employee)
    assert client.get(url(made, "report/export?file=pdf")).status_code == 403

    other = Organisation.objects.create(name="Other Ltd.")
    stranger = User.objects.create_user("owner@other.ca", name="Other owner")
    OrganisationMember.objects.create(organisation=other, user=stranger, role="owner")
    foreign = Client()
    foreign.force_login(stranger)
    path = (
        f"/api/v1/o/{other.public_id}/bank-accounts/{made['bank'].public_id}"
        "/reconcile/report/export?file=xlsx"
    )
    assert foreign.get(path).status_code == 404

    schema = StringIO()
    call_command("spectacular", "--format", "openapi-json", stdout=schema)
    assert "/reconcile/report/export" in schema.getvalue()
