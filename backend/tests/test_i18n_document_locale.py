"""DocumentLocaleResolver (X-01-T05, ADR-0021): contact → Quebec rule → organisation → en-CA.

Acceptance: a contact in Quebec with no explicit language, organisation toggle on → fr-CA.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from numo9.contacts.models import Address, AddressKind
from numo9.i18n.documents import DocumentLocaleResolver, DocumentLocales, contact_province
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.contact_helpers import contact


def org(document: str = "en-ca", qc: bool = True) -> Any:
    return SimpleNamespace(default_document_locale=document, qc_contacts_default_fr=qc)


def person(choice: str = "", province: str = "") -> Any:
    """A contact with the X-02-T23 field (``document_language``; "" = not chosen)."""
    return SimpleNamespace(document_language=choice, province=province)


resolve = DocumentLocaleResolver().resolve


def test_quebec_contact_without_a_choice_gets_french_when_the_toggle_is_on() -> None:
    assert resolve(person(province="QC"), org()) == DocumentLocales("fr-ca", None, "quebec")


@pytest.mark.parametrize(
    ("contact", "organisation", "expected"),
    [
        # the contact's explicit choice wins over the Quebec rule and the organisation
        (person("en-ca", "QC"), org("fr-ca"), DocumentLocales("en-ca", None, "contact")),
        (person("fr-CA", "ON"), org("en-ca"), DocumentLocales("fr-ca", None, "contact")),
        # bilingual: the organisation's document language first, the other one second
        (person("bilingual", "ON"), org("en-ca"), DocumentLocales("en-ca", "fr-ca", "contact")),
        (person("bilingual", "QC"), org("fr-ca"), DocumentLocales("fr-ca", "en-ca", "contact")),
        # Quebec rule off → the organisation's language
        (
            person(province="QC"),
            org("en-ca", qc=False),
            DocumentLocales("en-ca", None, "organisation"),
        ),
        # not in Quebec, no choice → the organisation's language
        (person(province="ON"), org("fr-ca"), DocumentLocales("fr-ca", None, "organisation")),
        # nothing at all → en-CA
        (None, None, DocumentLocales("en-ca", None, "default")),
        (person("de-de"), SimpleNamespace(), DocumentLocales("en-ca", None, "default")),
    ],
)
def test_precedence(contact: Any, organisation: Any, expected: DocumentLocales) -> None:
    assert resolve(contact, organisation) == expected


def test_result_shape_primary_and_optional_secondary() -> None:
    both = resolve(person("bilingual"), org("fr-ca"))
    assert both.bilingual and both.as_dict() == {"primary": "fr-ca", "secondary": "en-ca"}
    assert resolve(person("fr-ca"), org()).as_dict() == {"primary": "fr-ca"}


def test_the_senders_interface_language_takes_no_part() -> None:
    # Nothing about the user who sends is an input: same contact, same answer for anyone.
    assert resolve(person(province="QC"), org("en-ca")).primary == "fr-ca"


@pytest.mark.django_db
def test_province_comes_from_the_billing_address_then_the_shipping_address() -> None:
    organisation = Organisation.objects.create(name="Maple Leaf Supply Ltd.")
    with org_context(organisation):
        laval = contact(organisation, "Boulangerie Laval")
        Address(contact=laval, kind=AddressKind.SHIPPING, city="Ottawa", province="ON").save()
        assert contact_province(laval) == "ON"
        Address(contact=laval, kind=AddressKind.BILLING, city="Laval", province="QC").save()
        assert contact_province(laval) == "QC"
        # Today's Contact.language (B-01) is an explicit choice until X-02-T23's field exists.
        assert resolve(laval, organisation).source == "contact"
        laval.document_language = ""  # type: ignore[attr-defined]  # X-02-T23: not chosen
        assert resolve(laval, organisation) == DocumentLocales("fr-ca", None, "quebec")
        organisation.qc_contacts_default_fr = False
        assert resolve(laval, organisation) == DocumentLocales("en-ca", None, "organisation")
