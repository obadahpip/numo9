"""X-02-T46 — French demo organisation (``seed_fr_demo``): Montréal, registered for QST, French
contacts and a French revised invoice, for demos and UAT.

Checked: the organisation (French interface and documents, Quebec settings, GST/HST and QST
registrations, Quebec chart with the QST control account), the contacts (three French in
Quebec, one English, one bilingual) and their resolved languages. The invoice is approved and
revised, and revision 1 prints in French with TPS/TVQ and the French reason. A second run adds
nothing. The command refuses with DEBUG off unless --force.
"""

from __future__ import annotations

import datetime as dt
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.test import override_settings

from numo9.contacts.models import Contact
from numo9.documents.issued import rendition
from numo9.i18n.demo import NAME, build_fr_demo
from numo9.ledger.models import Account
from numo9.orgsettings.models import TaxRegistration
from numo9.sales.models import InvoiceRevision
from numo9.sales.pdf import render_invoice_pdf
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.fr_pdf_helpers import pdf_text

pytestmark = pytest.mark.django_db


def test_french_demo_organisation() -> None:
    demo = build_fr_demo("elise@demo.example.ca", day=dt.date(2026, 11, 2))
    org = demo.organisation
    assert demo.created and (org.locale, org.default_document_locale) == ("fr-ca", "fr-ca")
    assert demo.owner.locale == "fr-ca"
    with org_context(org):
        assert set(TaxRegistration.objects.values_list("type", flat=True)) >= {"rt", "qst"}
        assert Account.objects.filter(system_role="qst_payable").exists()
        languages = {c.display_name: c.document_locales() for c in Contact.objects.all()}
        assert sum(1 for x in languages.values() if x.primary == "fr-ca" and not x.secondary) == 3
        assert languages["Maple Leaf Supply Ltd."].primary == "en-ca"
        assert languages["Capital Bilingual Services Inc."].bilingual
        revisions = list(InvoiceRevision.objects.filter(invoice=demo.invoice).order_by("revision"))
        assert [r.revision for r in revisions] == [0, 1]
        assert rendition("invoice", demo.invoice.public_id).language == "fr-ca"  # type: ignore[union-attr]
    text = pdf_text(render_invoice_pdf(demo.invoice))
    for words in ("Facture", "TPS", "TVQ", "remplace la version", "Café du Plateau inc."):
        assert words.replace(" ", "") in text.replace(" ", ""), (words, text)


def test_second_run_adds_nothing_and_debug_guard() -> None:
    out = StringIO()
    with override_settings(DEBUG=True):
        call_command("seed_fr_demo", "--owner", "elise@demo.example.ca", stdout=out)
        call_command("seed_fr_demo", "--owner", "elise@demo.example.ca", stdout=out)
    assert "created" in out.getvalue() and "already exists" in out.getvalue()
    assert Organisation.objects.filter(name=NAME).count() == 1
    with override_settings(DEBUG=False), pytest.raises(CommandError):
        call_command("seed_fr_demo", "--owner", "x@demo.example.ca")
