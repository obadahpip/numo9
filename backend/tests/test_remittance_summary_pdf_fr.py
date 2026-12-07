"""X-02-T35 — French remittance summary (PD7A-style « Sommaire des retenues à la source »):
RPC / RPC2 / AE / impôt with the employee and employer shares, amounts in fr-CA; FR fixture."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.remittances.pdf import remittance_summary_context, render_remittance_summary_pdf
from numo9.tenancy.context import org_context
from tests.fr_pdf_helpers import assert_french, matches_fixture, pdf_text
from tests.test_remittances_summary import ctx, frozen  # noqa: F401 — fixtures

pytestmark = pytest.mark.django_db


def test_french_remittance_summary(ctx: dict[str, Any]) -> None:  # noqa: F811
    remittance = ctx["rem"]
    with org_context(ctx["org"]):
        context = remittance_summary_context(remittance)
    assert sum((r["total"] for r in context["rows"]), Decimal("0")) == context["total"]
    text = pdf_text(render_remittance_summary_pdf(remittance, "fr-ca"))
    assert_french(
        text,
        [
            "Sommaire des retenues à la source",
            "Organisme Agence du revenu du Canada",
            "Catégorie d’auteur de versement",
            "Masse salariale brute",
            "Employés de la dernière période de paie",
            "Montant par composante",
            "RPC",
            "AE",
            "Impôt sur le revenu (fédéral + provincial)",
            "Montant du versement",
            "Paies de la période",
        ],
        ["Remittance amount", "Gross payroll", "Income tax (federal"],
    )
    matches_fixture("remittance_summary.txt", text)
    english = pdf_text(render_remittance_summary_pdf(remittance, "en-ca"))
    assert "Source deductions remittance summary" in english
