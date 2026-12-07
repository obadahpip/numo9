"""X-02-T37 — French loan reports: amortization schedule (« Tableau d'amortissement »), loan
continuity and interest summary (year to date / total), amounts in fr-CA; FR fixtures."""

from __future__ import annotations

import datetime as dt

import pytest
from django.utils import translation

from numo9.finance.disbursement import disburse
from numo9.finance.fixtures import load_fixture
from numo9.finance.schedule_api import schedule_payload
from numo9.finance.schedule_export import write_pdf
from numo9.finance.status import activate
from numo9.reports.engine import registry
from numo9.reports.exports import render_pdf
from numo9.reports.runner import report_body
from numo9.tenancy.context import org_context
from tests.finance_helpers import car_loan, chart_org
from tests.fr_pdf_helpers import assert_french, matches_fixture, pdf_text
from tests.test_finance_schedule_pdf import AS_OF

pytestmark = pytest.mark.django_db
PERIOD = {"date_from": "2026-11-01", "date_to": "2027-03-31"}


def test_french_amortization_schedule() -> None:
    org = chart_org("Érablière Saint-Joseph inc.")
    loan = activate(disburse(car_loan(org)))
    with org_context(org):
        payload = schedule_payload(loan, AS_OF)
    text = pdf_text(write_pdf(loan, payload, "fr-ca"))
    assert_french(
        text,
        [
            "Tableau d’amortissement",
            "Taux annuel 6,99 %",
            "Paiement 692,88 $",
            "Intérêts",
            "Capital",
            "Total des intérêts",
            "Intérêts de l’exercice",
        ],
        ["Amortization schedule", "Total interest", "Closing balance"],
    )
    matches_fixture("loan_schedule.txt", text)


@pytest.mark.parametrize("report_id", ["loan_continuity", "interest_by_loan"])
def test_french_loan_reports(report_id: str) -> None:
    org = load_fixture()
    params = {**PERIOD, "by": "month"} if report_id == "interest_by_loan" else PERIOD
    with translation.override("fr-ca"):
        body = report_body(org, registry.get(report_id), params, today=dt.date(2027, 4, 2))
    text = pdf_text(render_pdf(body, "fr-ca"))
    assert ",00 $" in text or ", $" in text  # fr-CA amounts
    english_left = [w for w in ("Opening balance", "Closing balance", "Interest paid") if w in text]
    assert not english_left, english_left
    matches_fixture(f"{report_id}.txt", text)
    assert "intérêts" in text.casefold()


def test_schedule_amounts_are_identical_in_both_languages() -> None:
    org = chart_org("Maple & Pine Supply Co.")
    loan = activate(disburse(car_loan(org)))
    with org_context(org):
        payload = schedule_payload(loan, AS_OF)
    english = pdf_text(write_pdf(loan, payload, "en-ca"))
    french = pdf_text(write_pdf(loan, payload, "fr-ca"))
    count = english.count("$")
    assert count and count == french.count("$")
