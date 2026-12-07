"""X-02-T31 — French quote PDF (« Soumission », glossary) with optional lines, alternatives,
the deposit and the e-signature block (hand-signature lines, or the online acceptance)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.sales.models import QuoteAcceptance
from numo9.sales.pdf import render_quote_pdf
from numo9.tenancy.context import org_context
from tests.fr_pdf_helpers import assert_french, matches_fixture, pdf_text
from tests.quote_helpers import quote
from tests.test_invoice_pdf_fr import books  # noqa: F401 — fixture

pytestmark = pytest.mark.django_db
HST = "sales.ON.standard"
ENGLISH = ["Quote number", "Valid until", "Total tax", "Deposit on acceptance", "Acceptance"]


def _french_quote(data: dict[str, Any]) -> Any:
    customer = data["customers"]["ON"]
    with org_context(data["org"]):
        customer.document_language = "fr-ca"
        customer.save()
    return quote(
        data,
        [
            {"description": "Armoires de cuisine", "quantity": "1", "price": "8000", "tax": HST},
            {
                "description": "Éclairage sous les armoires",
                "price": "600",
                "tax": HST,
                "is_optional": True,
            },
            {
                "description": "Comptoir de quartz",
                "price": "3000",
                "tax": HST,
                "alternative_group": "A",
            },
            {
                "description": "Comptoir de granit",
                "price": "2500",
                "tax": HST,
                "alternative_group": "A",
                "selected": False,
            },
        ],
        title="Rénovation de cuisine",
        deposit_type="percent",
        deposit_value=Decimal("25"),
    )


def test_french_quote_with_choices_deposit_and_signature_lines(books: dict[str, Any]) -> None:  # noqa: F811
    text = pdf_text(render_quote_pdf(_french_quote(books)))
    assert_french(
        text,
        [
            "Soumission",
            "Numéro de soumission QU-0001",
            "Valide jusqu’au",
            "(facultative)",
            "Comptoir de granit (option A)",
            "Sous-total 11 000,00 $",
            "TVH (Ont.) 1 430,00 $",
            "Total des taxes 1 430,00 $",
            "Total (CAD) 12 430,00 $",
            "Acompte à l’acceptation 3 107,50 $",
            "Acceptation",
            "Pour accepter cette soumission",
            "Signature",
        ],
        ENGLISH,
    )
    matches_fixture("quote.txt", text)


def test_french_quote_accepted_online_shows_the_evidence(books: dict[str, Any]) -> None:  # noqa: F811
    item = _french_quote(books)
    with org_context(books["org"]):
        QuoteAcceptance.objects.create(
            organisation=books["org"],
            quote=item,
            typed_name="Élise Tremblay",
            pdf_key="k",
            pdf_sha256="a" * 64,
            accepted_at=dt.datetime(2026, 11, 7, 15, 0, tzinfo=dt.UTC),
        )
    text = pdf_text(render_quote_pdf(item))
    assert_french(
        text,
        [
            "Acceptée électroniquement par Élise Tremblay le 7 novembre 2026.",
            "Preuve d’acceptation (SHA-256 du PDF accepté) :",
        ],
        ENGLISH,
    )
    assert "Pour accepter cette soumission" not in text
