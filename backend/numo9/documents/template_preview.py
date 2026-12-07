"""Template editor preview (X-02-T45): the same document side by side in English and French,
filled with Canadian sample data, never NZ/US/UK samples (gap-43).

Two sample customers:

- ``toronto``: Maple Leaf Supply Ltd., Toronto ON. English, HST 13 % (ON).
- ``montreal``: Café Saint-Laurent inc., Montréal QC. French, TPS 5 % + TVQ 9,975 %, and the
  issuer's QST number.

``render_sample(kind, sample)`` renders ``invoice`` or ``statement`` through the real document
templates, in the sample's language, with the issuer's legal name from the organisation when it
has one. ``GET o/<org>/documents/templates/preview?kind=&sample=`` serves the PDF to the
editor's two frames.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
from decimal import Decimal
from typing import Any

from django.utils import translation

KINDS = ("invoice", "statement")
SAMPLES = {"toronto": "en-ca", "montreal": "fr-ca"}

TORONTO = {
    "legal_name": "Maple Leaf Supply Ltd.",
    "address_line": "120 King Street West",
    "city": "Toronto",
    "province": "ON",
    "postal_code": "M5V 2T6",
}
MONTREAL = {
    "legal_name": "Café Saint-Laurent inc.",
    "address_line": "4321, boulevard Saint-Laurent",
    "city": "Montréal",
    "province": "QC",
    "postal_code": "H2W 1Z8",
}


def _money(value: str) -> Decimal:
    return Decimal(value).quantize(Decimal("0.01"))


def invoice_sample(sample: str) -> dict[str, Any]:
    from numo9.sales.pdf import sample_invoice_context

    language = SAMPLES[sample]
    with translation.override(language):
        context = sample_invoice_context()
    if sample == "toronto":
        return {**context, "customer": dict(TORONTO)}
    lines = [
        ("Tenue de livres — octobre 2026", "1", "850.00"),
        ("Préparation des déclarations de TPS et de TVQ", "1", "275.00"),
        ("Traitement de la paie (aux deux semaines)", "2", "62.50"),
    ]
    rows: list[dict[str, Any]] = []
    for description, quantity, unit in lines:
        amount = _money(str(Decimal(quantity) * Decimal(unit)))
        rows.append(
            {
                "description": description,
                "quantity": Decimal(quantity),
                "unit": Decimal(unit),
                "amount": amount,
                "discount_percent": "",
                "discount_amount": None,
                "tax_code": "TPS + TVQ (QC)",
            }
        )
    subtotal: Decimal = sum((Decimal(row["amount"]) for row in rows), Decimal("0.00"))
    gst = _money(str(subtotal * Decimal("0.05")))
    qst = _money(str(subtotal * Decimal("0.09975")))
    total = subtotal + gst + qst
    return {
        **context,
        "customer": dict(MONTREAL),
        "lines": rows,
        "subtotal": subtotal,
        "taxes": [
            {"key": "gst", "name": "TPS 5 %", "amount": gst},
            {"key": "qst", "name": "TVQ 9,975 %", "amount": qst},
        ],
        "tax": gst + qst,
        "total": total,
        "amount_due": total,
        "terms": "Net 30 jours",
        "reference": "BC 7781",
        "notes": "Merci de votre confiance. Paiement par chèque ou virement Interac.",
        "issuer": {**context["issuer"], "qst_number": "1234567890TQ0001"},
    }


def statement_sample(sample: str) -> Any:
    from numo9.contacts.statements import Party, sample_statement

    document = sample_statement()
    customer = TORONTO if sample == "toronto" else MONTREAL
    return dataclasses.replace(document, contact=Party(**customer))


def render_sample(kind: str, sample: str, organisation: Any = None) -> bytes:
    if kind not in KINDS or sample not in SAMPLES:
        raise ValueError(f"{kind}/{sample}")
    language = SAMPLES[sample]
    legal_name = _legal_name(organisation)
    if kind == "statement":
        from numo9.contacts.statements import render_statement_pdf

        document = statement_sample(sample)
        if legal_name:
            document = dataclasses.replace(
                document, issuer=dataclasses.replace(document.issuer, legal_name=legal_name)
            )
        return render_statement_pdf(document, locale=language)
    from numo9.documents.pdf import render_pdf
    from numo9.sales.pdf import TEMPLATE

    context = invoice_sample(sample)
    if legal_name:
        context["issuer"] = {**context["issuer"], "legal_name": legal_name}
    context["issue_date"], context["due_date"] = dt.date(2026, 10, 26), dt.date(2026, 11, 25)
    return render_pdf(TEMPLATE, {**context, "secondary_locale": ""}, locale=language)


def _legal_name(organisation: Any) -> str:
    if organisation is None:
        return ""
    from numo9.orgsettings.service import get_settings

    return str(getattr(get_settings(organisation), "legal_name", "") or "")
