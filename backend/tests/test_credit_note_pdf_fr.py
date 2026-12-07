"""X-02-T29 — French credit note PDF (« Note de crédit »): fixture snapshot."""

from __future__ import annotations

from typing import Any

import pytest

from numo9.sales.credit_notes import approve
from numo9.sales.pdf import render_credit_note_pdf
from numo9.sales.posting import approve as approve_invoice
from tests.fr_pdf_helpers import assert_french, matches_fixture, pdf_text
from tests.sales_helpers import draft
from tests.test_credit_note_posting import credit
from tests.test_invoice_pdf_fr import books  # noqa: F401 — fixture

pytestmark = pytest.mark.django_db


def test_french_credit_note(books: dict[str, Any]) -> None:  # noqa: F811
    invoice = approve_invoice(
        draft(books, [("3", "250.00", "sales.QC.standard")], province="QC"), books["owner"]
    )
    note = credit(
        books,
        [("1", "250.00", "sales.QC.standard")],
        province="QC",
        invoice=invoice,
        notes="Une chaise retournée endommagée.",
    )
    text = pdf_text(render_credit_note_pdf(approve(note, books["owner"])))
    assert_french(
        text,
        [
            "Note de crédit",
            "Crédit à",
            "Numéro de la note de crédit CN-0001",
            "Facture créditée INV-0001",
            "Sous-total 250,00 $",
            "TPS 12,50 $",
            "TVQ 24,94 $",
            "Crédit total (CAD) 287,44 $",
            "Crédit restant",
            "Numéro d’inscription à la TPS/TVH : 123456782 RT 0001",
        ],
        english=["Credit note", "Credit to", "Credits invoice", "Credit remaining", "Subtotal"],
    )
    assert "Avis de paiement" not in text  # nothing is owed
    matches_fixture("credit_note.txt", text)
