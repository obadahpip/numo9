"""X-02-T30 — French customer and supplier statements (« État de compte »): outstanding and
activity, totals and aging in fr-CA; French fixtures."""

from __future__ import annotations

import dataclasses
from decimal import Decimal

from numo9.contacts.statements import Party, StatementKind, render_statement_pdf, sample_statement
from numo9.i18n.fmt import money
from tests.fr_pdf_helpers import assert_french, matches_fixture, pdf_text

ENGLISH = ["Statement", "Amount due", "Opening balance", "Due date", "As at", "Balance"]


def test_french_outstanding_statement() -> None:
    statement = sample_statement(StatementKind.OUTSTANDING)
    text = pdf_text(render_statement_pdf(statement, locale="fr-ca"))
    total = money(statement.amount_due, "fr-ca").replace(" ", " ")
    assert total == "3 729,00 $"
    assert_french(
        text,
        [
            "État de compte des soldes impayés",
            "État de compte de",
            "Au",
            "Date d’échéance",
            "Courant",
            "En retard de 1 à 30 jours",
            "Plus de 90 jours",
            f"Montant dû (CAD) {total}",
            "Veuillez indiquer votre numéro de compte avec votre paiement.",
        ],
        english=ENGLISH,
    )
    assert sum(statement.aging.values(), Decimal("0")) == statement.amount_due
    matches_fixture("statement_outstanding.txt", text)


def test_french_activity_statement() -> None:
    text = pdf_text(render_statement_pdf(sample_statement(StatementKind.ACTIVITY), locale="fr-ca"))
    assert_french(
        text, ["État de compte des opérations", "Période", "Solde d’ouverture", "Solde"], ENGLISH
    )
    matches_fixture("statement_activity.txt", text)


def test_french_supplier_statement_uses_the_same_wording() -> None:
    statement = dataclasses.replace(
        sample_statement(StatementKind.OUTSTANDING),
        contact=Party(
            legal_name="Fournitures Laval inc.",
            address_line="1200, boul. Saint-Martin Ouest",
            city="Laval",
            province="QC",
            postal_code="H7S 2E4",
        ),
    )
    text = pdf_text(render_statement_pdf(statement, locale="fr-ca"))
    assert_french(text, ["État de compte", "Fournitures Laval inc.", "Montant dû"], ENGLISH)
