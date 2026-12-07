"""X-02-T36 — French tax reports: GST/HST return worksheet with the CRA's French line names,
QST return worksheet with Revenu Québec's FPZ-500 wording, tax summary / by document / ITC-ITR
detail / tax-to-GL tie-out; line numbers unchanged; FR fixtures."""

from __future__ import annotations

import datetime as dt

import pytest
from django.utils import translation

from numo9.reports.engine import registry
from numo9.reports.exports import render_pdf as render_report_pdf
from numo9.reports.header import header_for
from numo9.tax import returns
from numo9.tax.return_export import render_pdf, rows
from numo9.tenancy.context import org_context
from tests.fr_pdf_helpers import assert_french, matches_fixture, pdf_text
from tests.qst_helpers import june_qst_books
from tests.tax_report_helpers import Q2, june_books, tax_books

pytestmark = pytest.mark.django_db
RANGE = {"date_from": Q2[0].isoformat(), "date_to": Q2[1].isoformat()}


def test_french_gst_hst_return_keeps_the_line_numbers() -> None:
    books = june_books()
    with org_context(books["org"]):
        tax_return = returns.prepare(books["period"], books["owner"])
        english, french = rows(tax_return, "en-ca"), rows(tax_return, "fr-ca")
        text = pdf_text(render_pdf(tax_return, "fr-ca"))
    assert [r[0] for r in english] == [r[0] for r in french]  # line numbers never change
    assert [r[2] for r in english] == [r[2] for r in french]  # nor the amounts
    assert all(e[1] != f[1] for e, f in zip(english, french, strict=True) if e[1])
    assert_french(
        text,
        ["Déclaration de TPS/TVH", "Ligne", "Montant", "Période de déclaration : du"],
        ["GST/HST return", "Reporting period"],
    )
    matches_fixture("gst_hst_return.txt", text)


def test_french_qst_return_uses_the_fpz_500_wording() -> None:
    books = june_qst_books()
    with org_context(books["org"]):
        tax_return = returns.prepare(books["period"], books["owner"])
        text = pdf_text(render_pdf(tax_return, "fr-ca"))
        french = rows(tax_return, "fr-ca")
    assert_french(
        text, ["Déclaration de TVQ", "Formulaire de Revenu Québec FPZ-500"], ["QST return"]
    )
    assert any(line == "205" for line, _label, _amount in french)
    matches_fixture("qst_return.txt", text)


@pytest.mark.parametrize(
    ("report_id", "labels"),
    [
        ("tax_summary", ["Sommaire des taxes", "Ventes — taxe perçue", "Achats — CTI et RTI"]),
        ("tax_detail", ["Détail des taxes par document"]),
        ("itc_detail", ["Détail des CTI et des RTI"]),
        ("tax_tie_out", ["Rapprochement des taxes et du grand livre"]),
    ],
)
def test_french_tax_reports(report_id: str, labels: list[str]) -> None:
    books = tax_books()
    report = registry.get(report_id)
    with translation.override("fr-ca"):
        result = report.run(books["org"], RANGE)
        data = result.as_dict()
        data["header"] = header_for(
            books["org"], report, result.params, today=dt.date(2026, 7, 15)
        ).as_dict()
    text = pdf_text(render_report_pdf(data, "fr-ca"))
    assert_french(text, labels, ["Tax summary", "Sales — tax collected", "Tie-out"])
    if report_id == "tax_summary":
        assert "195,00 $" in text and "143,00 $" in text and "52,00 $" in text
        matches_fixture("tax_summary.txt", text)
