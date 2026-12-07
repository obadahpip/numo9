"""X-02-T33 — French pay stub (« Talon de paie ») for a Quebec employee: RRQ / RRQ2, AE, RQAP,
impôt fédéral / du Québec, avantages imposables, cumul annuel — labels per the glossary
(T4127, TP-1015.G); FR fixture."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from numo9.payroll.stub_data import assemble
from numo9.payroll.stub_pdf import render_stub_pdf
from tests.fr_pdf_helpers import assert_french, matches_fixture, pdf_text
from tests.payroll_run_helpers import payroll_team
from tests.payroll_stub_helpers import ER, B, E, S, add_line, new_run, stub_org
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db

QUEBEC = [
    (E, "salary", "2500.00"),
    (B, "group_term_life", "18.40"),
    (S, "qpp", "152.30"),
    (S, "qpp2", "4.10"),
    (S, "ei", "32.75"),
    (S, "qpip", "12.35"),
    (S, "federal_tax", "210.40"),
    (S, "quebec_tax", "245.80"),
    (ER, "qpp_employer", "152.30"),
    (ER, "ei_employer", "45.85"),
    (ER, "qpip_employer", "17.30"),
]


@pytest.fixture
def stub() -> dict[str, Any]:
    org = stub_org()
    team = payroll_team(org)
    elise = worker(
        org,
        legal_first_name="Élise",
        legal_last_name="Gagnon",
        email="elise@exemple.qc.ca",
        status="active",
        language="fr-ca",
        province_of_employment="QC",
        city="Montréal",
        province="QC",
        pay_method="cheque",
    )
    run = new_run(org, dt.date(2026, 12, 11))
    line = add_line(run, elise, QUEBEC, province="QC")
    del team  # not posted: a Quebec chart (QPP payable) is not mapped in these books
    return {"org": org, "line": line}


def test_french_quebec_pay_stub(stub: dict[str, Any]) -> None:
    data = assemble(stub["line"])
    text = pdf_text(render_stub_pdf(data, stub["org"]).pdf)
    assert_french(
        text,
        [
            "Talon de paie",
            "Période de paie",
            "Date de paie",
            "Gains",
            "Salaire régulier",
            "Avantages imposables (non versés en espèces)",
            "Retenues",
            "Cotisations au RRQ",
            "Deuxièmes cotisations au RRQ (RRQ2)",
            "Cotisations à l’AE",
            "Cotisations au RQAP",
            "Impôt fédéral sur le revenu",
            "Impôt du Québec",
            "Payé par votre employeur (non retenu)",
            "RRQ (employeur)",
            "RQAP (employeur)",
            "Cumul annuel",
            "Salaire brut",
            "Total des retenues",
            "Salaire net",
            "Assurance-vie collective temporaire",
            "1 842,30 $",  # 2 500,00 − 657,70
        ],
        ["Pay stub", "Deductions", "Year to date", "QPP contributions", "Net pay"],
    )
    matches_fixture("pay_stub_qc.txt", text)
