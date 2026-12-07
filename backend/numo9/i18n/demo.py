"""French demo organisation (X-02-T46), for demos and UAT in French:

    python manage.py seed_fr_demo --owner elise@example.ca [--password …]

- **Érablière Saint-Laurent inc.**, Montréal QC: interface and documents in French, Quebec
  chart (``load_template(org, "QC")``), registered for GST/HST and QST. It is "QST registered"
  through a ``TaxRegistration`` (qst) next to the GST/HST one (rt).
- **Contacts**: three French customers in Quebec (Montréal, Québec, Sherbrooke), one English
  customer in Toronto and one bilingual customer in Ottawa, each with a person to email.
- **A French revised invoice**: an invoice to the Montréal customer (TPS + TVQ), approved, then
  revised (« Correction de prix : 9 heures au lieu de 10 »). Revision -1 is issued in French.

Idempotent: a second run finds the organisation by name and adds nothing. Dev and staging only:
it refuses to run with ``DEBUG`` off unless ``force``.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction

NAME = "Érablière Saint-Laurent inc."
REASON = "Correction de prix : 9 heures au lieu de 10"
TAX_CODE = "sales.QC.standard"

CONTACTS: tuple[dict[str, Any], ...] = (
    {
        "display_name": "Café du Plateau inc.",
        "document_language": "fr-ca",
        "address": ("4321, boulevard Saint-Laurent", "Montréal", "QC", "H2W 1Z8"),
        "person": ("Sophie", "Tremblay", "comptes@cafeduplateau.example.ca"),
    },
    {
        "display_name": "Quincaillerie Vieux-Québec ltée",
        "document_language": "fr-ca",
        "address": ("85, rue Saint-Jean", "Québec", "QC", "G1R 1N4"),
        "person": ("Marc", "Gagnon", "factures@quincaillerie-vq.example.ca"),
    },
    {
        "display_name": "Fromagerie des Cantons SENC",
        "document_language": "fr-ca",
        "address": ("210, rue King Ouest", "Sherbrooke", "QC", "J1H 1P8"),
        "person": ("Julie", "Bouchard", "admin@fromageriecantons.example.ca"),
    },
    {
        "display_name": "Maple Leaf Supply Ltd.",
        "document_language": "en-ca",
        "address": ("120 King Street West", "Toronto", "ON", "M5V 2T6"),
        "person": ("Dana", "Lee", "ap@mapleleafsupply.example.ca"),
    },
    {
        "display_name": "Capital Bilingual Services Inc.",
        "document_language": "bilingual",
        "address": ("45 Sparks Street", "Ottawa", "ON", "K1P 5A9"),
        "person": ("Alex", "Roy", "comptes@capitalbilingue.example.ca"),
    },
)


@dataclass(frozen=True)
class Demo:
    organisation: Any
    owner: Any
    contacts: dict[str, Any]
    invoice: Any
    created: bool


def _owner(email: str, password: str | None) -> Any:
    from numo9.accounts.models import User

    user = User.objects.filter(email=email).first()
    if user is None:
        user = User.objects.create_user(email=email, password=password, name="Élise Bergeron")
        if not password:
            user.set_unusable_password()
    user.locale = "fr-ca"
    user.save()
    return user


def _organisation(owner: Any) -> Any:
    from numo9.ledger.template import load_template
    from numo9.orgsettings.models import TaxRegistration
    from numo9.orgsettings.service import get_settings
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import Organisation, OrganisationMember

    org = Organisation.objects.create(
        name=NAME, locale="fr-ca", default_document_locale="fr-ca", qc_contacts_default_fr=True
    )
    OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
    with org_context(org):
        settings = get_settings(org)
        settings.legal_name = NAME
        settings.physical_province = "QC"
        settings.mailing_line1 = "1200, rue Sherbrooke Ouest, bureau 800"
        settings.mailing_city, settings.mailing_province = "Montréal", "QC"
        settings.mailing_postal_code = "H3A 1H6"
        settings.save()
    load_template(org, "QC")
    with org_context(org):
        for kind, number in (("rt", "123456782RT0001"), ("qst", "1234567890TQ0001")):
            TaxRegistration(
                organisation=org, type=kind, number=number, effective_from=dt.date(2020, 1, 1)
            ).save()
    return org


def _contacts(org: Any) -> dict[str, Any]:
    from numo9.contacts.models import Address, AddressKind, Contact, ContactPerson
    from numo9.tenancy.context import org_context

    found: dict[str, Any] = {}
    with org_context(org):
        for spec in CONTACTS:
            contact = Contact(
                organisation=org,
                display_name=spec["display_name"],
                legal_name=spec["display_name"],
                roles=["customer"],
                document_language=spec["document_language"],
            )
            contact.save()
            line1, city, province, postal = spec["address"]
            Address(
                organisation=org,
                contact=contact,
                kind=AddressKind.BILLING,
                country="CA",
                line1=line1,
                city=city,
                province=province,
                postal_code=postal,
            ).save()
            first, last, email = spec["person"]
            ContactPerson.objects.create(
                organisation=org,
                contact=contact,
                first_name=first,
                last_name=last,
                email=email,
                include_in_emails=True,
                is_primary=True,
            )
            found[spec["display_name"]] = contact
    return found


def _revised_invoice(org: Any, owner: Any, customer: Any, day: dt.date) -> Any:
    from numo9.ledger.models import Account
    from numo9.sales.models import Invoice, InvoiceLine
    from numo9.sales.posting import approve, recalculate
    from numo9.sales.revise import revise
    from numo9.sales.revisions import build_revision
    from numo9.tax.resolver import code_for
    from numo9.tenancy.context import org_context

    with org_context(org):
        revenue = Account.objects.filter(subtype="revenue").order_by("code").first()
        invoice = Invoice(organisation=org, contact=customer, date=day, reference="DEMO-FR")
        invoice.save()
        InvoiceLine(
            organisation=org,
            document=invoice,
            position=0,
            description="Services-conseils en aménagement (heures)",
            quantity=Decimal("10"),
            unit_price=Decimal("100.00"),
            account=revenue,
            tax_code=code_for(TAX_CODE, "sales", day, org),
        ).save()
        recalculate(invoice)
    approved = approve(invoice, owner)
    with org_context(org):
        approved.refresh_from_db()
        opened = build_revision(approved)
    opened.lines[0]["quantity"] = Decimal("9")
    opened.reason = REASON
    revise(approved, opened, owner)
    with org_context(org):
        approved.refresh_from_db()
    return approved


def build_fr_demo(
    owner_email: str, password: str | None = None, day: dt.date | None = None
) -> Demo:
    from django.utils import timezone

    from numo9.tenancy.models import Organisation

    existing = Organisation.objects.filter(name=NAME).first()
    owner = _owner(owner_email, password)
    if existing is not None:
        from numo9.contacts.models import Contact
        from numo9.sales.models import Invoice
        from numo9.tenancy.context import org_context

        with org_context(existing):
            contacts = {c.display_name: c for c in Contact.objects.all()}
            invoice = Invoice.objects.filter(reference="DEMO-FR").first()
        return Demo(existing, owner, contacts, invoice, created=False)
    with transaction.atomic():
        org = _organisation(owner)
        contacts = _contacts(org)
    invoice = _revised_invoice(
        org, owner, contacts["Café du Plateau inc."], day or timezone.localdate()
    )
    return Demo(org, owner, contacts, invoice, created=True)
