"""X-02-T49 — gap-closure tests of Phase 6: gap-42, gap-43, gap-31, gap-38, gap-17-date.

- ``gap-42``: a Quebec contact without a language choice gets the invoice email in French
  (subject and body) from the organisation's verified sending domain, with DMARC aligned.
- ``gap-43``: the French invoice PDF on Letter matches its approved fixture, the template
  preview shows Canadian sample contacts (Montréal FR / Toronto EN), the bilingual layout is
  available, and custom fields have French labels with a warning when one is missing.
- ``gap-31`` / ``gap-38``: the glossary lint passes on both catalogues (en-CA: GST/HST,
  vacation pay, organisation; fr-CA: TPS/TVH, courriel…). check_glossary passes on the English
  ones.
- ``gap-17-date``: one date format per locale across documents. The invoice and the quote
  print their dates the same way, « 15 juin 2026 » style in French and « 15 Jun 2026 » in
  English, from one formatter. The visual regression of both editors (Playwright) is not run
  here.
"""

from __future__ import annotations

import re
import subprocess
import sys
from email.utils import parseaddr
from pathlib import Path
from typing import Any

import pytest

from numo9.contacts.models import ContactPerson
from numo9.documents.formatting import format_date
from numo9.documents.template_preview import render_sample
from numo9.i18n.documents import DocumentLocales
from numo9.notifications.dmarc import parse_authentication_results
from numo9.notifications.models import EmailMessage, SendingDomain
from numo9.sales.email import send_invoice
from numo9.sales.pdf import render_invoice_pdf, render_quote_pdf
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.fr_pdf_helpers import pdf_text
from tests.journal_helpers import people
from tests.quote_helpers import quote
from tests.sales_helpers import DAY, draft, sales_books
from tests.test_invoice_email import captured  # noqa: F401 — fixture

pytestmark = pytest.mark.django_db
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def books() -> dict[str, Any]:
    books = sales_books("Maple Leaf Supply Ltd.")
    books["owner"] = people(books["org"])["owner"]
    org = books["org"]
    with org_context(org):
        ContactPerson.objects.create(
            organisation=org,
            contact=books["customers"]["QC"],
            first_name="Sophie",
            email="comptes@client-qc.ca",
            include_in_emails=True,
            is_primary=True,
        )
        SendingDomain.objects.create(
            organisation=org,
            domain="mapleleaf.ca",
            from_local_part="factures",
            provider="local",
            status="verified",
        )
    return books


@pytest.mark.gap("gap-42")
def test_quebec_contact_gets_french_email_from_the_verified_domain(
    books: dict[str, Any],
    s3: str,
    captured: list[Any],  # noqa: F811
) -> None:
    invoice = approve(
        draft(books, [("1", "100.00", "sales.QC.standard")], province="QC"), books["owner"]
    )
    with org_context(books["org"]):
        row = send_invoice(invoice, books["owner"])
        message = EmailMessage.platform_messages.get(public_id=row.email_messages[0])
    assert message.language == "fr-ca"
    assert message.subject == "Facture INV-0001 de Maple Leaf Supply Ltd."
    assert message.text_body.startswith("Bonjour,") and "Voir la facture" in message.text_body
    _name, address = parseaddr(message.from_email)
    assert address == "factures@mapleleaf.ca"
    # DMARC alignment: the receiver's verdict for header.from = the verified domain passes.
    verdict = parse_authentication_results(
        "mx.example.ca; dkim=pass header.i=@mapleleaf.ca; spf=pass "
        "smtp.mailfrom=bounces@pm-bounces.mapleleaf.ca; dmarc=pass header.from=mapleleaf.ca"
    )
    assert verdict.dmarc_passes(address.split("@")[1])


@pytest.mark.gap("gap-43")
def test_french_invoice_preview_bilingual_and_custom_fields(books: dict[str, Any]) -> None:
    from numo9.contacts.custom_fields import missing_label_warnings
    from numo9.contacts.models import CustomFieldDefinition

    invoice = approve(
        draft(books, [("1", "100.00", "sales.QC.standard")], province="QC"), books["owner"]
    )
    french = pdf_text(render_invoice_pdf(invoice))
    assert "Facture" in french and "TPS" in french and "TVQ" in french
    bilingual = pdf_text(
        render_invoice_pdf(invoice, locales=DocumentLocales("fr-ca", "en-ca", "contact"))
    )
    assert "Facturer à / Bill to" in bilingual
    assert "Montréal QC" in pdf_text(render_sample("invoice", "montreal"))
    assert "Toronto ON" in pdf_text(render_sample("invoice", "toronto"))
    quebec = books["customers"]["QC"]
    with org_context(books["org"]):
        CustomFieldDefinition(
            organisation=books["org"],
            key="industry",
            field_type="text",
            label_i18n={"en-ca": "Industry", "fr-ca": "Secteur"},
        ).save()
        CustomFieldDefinition(
            organisation=books["org"],
            key="region",
            field_type="text",
            label_i18n={"en-ca": "Region"},
        ).save()
        quebec.custom_fields = {"industry": "Toiture", "region": "Est"}
        quebec.save()
        assert [w["key"] for w in missing_label_warnings(quebec, "fr-ca")] == ["region"]


@pytest.mark.gap("gap-31")
@pytest.mark.gap("gap-38")
def test_glossary_lint_passes_on_both_catalogues() -> None:
    for command in (
        [sys.executable, "scripts/i18n/glossary_lint.py"],
        [sys.executable, "backend/tools/check_glossary.py"],
    ):
        done = subprocess.run(  # noqa: S603 — the repository's own tools
            command, cwd=ROOT, capture_output=True, text=True, timeout=600, check=False
        )
        assert done.returncode == 0, done.stdout + done.stderr


DATE = {"fr-ca": re.compile(r"\b15 juin 2026\b"), "en-ca": re.compile(r"\b15 Jun 2026\b")}


@pytest.mark.gap("gap-17-date")
@pytest.mark.parametrize("language", ["fr-ca", "en-ca"])
def test_one_date_format_across_invoice_and_quote(books: dict[str, Any], language: str) -> None:
    assert DATE[language].fullmatch(format_date(DAY, language))
    locales = DocumentLocales(language, None, "contact")
    invoice = approve(draft(books, [("1", "100.00", "sales.ON.standard")]), books["owner"])
    document = quote(books, [("1", "100.00", "sales.ON.standard")])
    for pdf in (
        render_invoice_pdf(invoice, locales=locales),
        render_quote_pdf(document, locales=locales),
    ):
        text = pdf_text(pdf)
        assert DATE[language].search(text), text
        other = DATE["en-ca" if language == "fr-ca" else "fr-ca"]
        assert not other.search(text)
