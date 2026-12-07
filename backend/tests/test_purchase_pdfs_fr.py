"""X-02-T32 — French purchase order (« Bon de commande ») and remittance advice (« Avis de
paiement ») PDFs: French labels, fr-CA amounts and dates, fixtures."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from numo9.i18n.documents import DocumentLocales
from numo9.purchases.approvals import approve as approve_po
from numo9.purchases.pdf import render_purchase_order_pdf
from numo9.purchases.remittance import remittance_context, render_remittance_advice_pdf
from numo9.tenancy.context import org_context
from tests.fr_pdf_helpers import assert_french, matches_fixture, pdf_text
from tests.payment_helpers import add_payment, batch, payment_books, posted_bill
from tests.purchase_helpers import po, purchase_books

pytestmark = pytest.mark.django_db


def _french(contact: Any) -> None:
    with org_context(contact.organisation):
        contact.document_language = "fr-ca"
        contact.save()


def test_french_purchase_order() -> None:
    books = purchase_books()
    _french(books["supplier"])
    order = po(
        books,
        [("2", "150.00"), ("1", "75.50")],
        user=books["clerk"],
        delivery_instructions="Livrer au quai 3, entre 8 h et 16 h.",
        delivery_date=dt.date(2026, 7, 2),
    )
    text = pdf_text(render_purchase_order_pdf(approve_po(order, books["owner"])))
    assert_french(
        text,
        [
            "Bon de commande",
            "Fournisseur",
            "Numéro de BC PO-0001",
            "Date de livraison 2 juill. 2026",
            "Instructions",
            "Livrer au quai 3, entre 8 h et 16 h.",
            "Sous-total 375,50 $",
            "Total (CAD) 375,50 $",
        ],
        ["Purchase order", "PO number", "Delivery date", "Subtotal"],
    )
    matches_fixture("purchase_order.txt", text)


def test_french_remittance_advice() -> None:
    books = payment_books()
    _french(books["supplier"])
    first = posted_bill(books, "1130.00", "F-2201")
    second = posted_bill(books, "565.00", "F-2207")
    run = batch(books, method="eft")
    payments = [
        add_payment(run, first, "1107.40", discount="22.60"),
        add_payment(run, second, "565.00"),
    ]
    context = remittance_context(payments)
    assert str(context["total_paid"]) == "1672.40"
    text = pdf_text(render_remittance_advice_pdf(payments))
    assert_french(
        text,
        [
            "Avis de paiement",
            "Payé à",
            "Mode de paiement TEF (fichier CPA 005)",
            "Votre facture",
            "F-2201",
            "Escompte obtenu",
            "22,60 $",
            "Total payé (CAD) 1 672,40 $",
            "Ce paiement règle les factures énumérées ci-dessus. Merci.",
        ],
        ["Remittance advice", "Paid to", "Total paid", "Your invoice"],
    )
    matches_fixture("remittance_advice.txt", text)
    english = pdf_text(
        render_remittance_advice_pdf(payments, locales=DocumentLocales("en-ca", None, "contact"))
    )
    assert "Remittance advice" in english and "$1,672.40" in english


def test_remittance_advice_is_for_one_supplier() -> None:
    books = payment_books()
    run = batch(books)
    one = add_payment(run, posted_bill(books, "100.00", "A-1"), "100.00")
    other = add_payment(run, posted_bill(books, "50.00", "B-1", supplier="other"), "50.00")
    with pytest.raises(ValueError):
        remittance_context([one, other])
    with pytest.raises(ValueError):
        remittance_context([])
