"""Document and email language for a contact (X-01-T05, ADR-0021).

``DocumentLocaleResolver().resolve(contact, organisation)`` → ``DocumentLocales(primary,
secondary)``; first match wins:

1. the contact's **explicit** document language: ``en-ca``, ``fr-ca`` or ``bilingual`` (primary =
   the organisation's document language, secondary = the other locale);
2. a contact **in Quebec** (billing address, else shipping address) without an explicit choice →
   ``fr-ca`` when the organisation's ``qc_contacts_default_fr`` is on (Bill 96);
3. the organisation's ``default_document_locale``;
4. ``en-ca``.

The sender's interface language never takes part. The contact's choice is read from
``Contact.document_language`` (X-02-T23: ``en-ca`` / ``fr-ca`` / ``bilingual``, empty = not
chosen); objects without that attribute fall back to their ``language``. Contacts that existed
before X-02-T23 got their ``language`` as an explicit choice (migration), so their documents keep
today's language; the Quebec rule applies to contacts whose choice is empty.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .locale import DEFAULT, SUPPORTED, normalise_locale

BILINGUAL = "bilingual"
QUEBEC = "QC"


@dataclass(frozen=True)
class DocumentLocales:
    primary: str
    secondary: str | None = None
    #: ``contact``, ``quebec``, ``organisation`` or ``default``.
    source: str = "default"

    @property
    def bilingual(self) -> bool:
        return self.secondary is not None

    def as_dict(self) -> dict[str, str]:
        result = {"primary": self.primary}
        if self.secondary:
            result["secondary"] = self.secondary
        return result


def _other(locale: str) -> str:
    return next(code for code in SUPPORTED if code != locale)


def contact_choice(contact: Any) -> str | None:
    """The contact's explicit choice: a locale, ``bilingual``, or None (not chosen)."""
    if hasattr(contact, "document_language"):
        value = str(getattr(contact, "document_language", "") or "").strip().lower()
    else:
        value = str(getattr(contact, "language", "") or "").strip().lower()
    if value == BILINGUAL:
        return BILINGUAL
    return normalise_locale(value)


def contact_province(contact: Any) -> str:
    """Province of the contact's billing address, else its shipping address ("" if none)."""
    if hasattr(contact, "province"):
        return str(contact.province or "").upper()
    addresses = getattr(contact, "addresses", None)
    if addresses is None or getattr(contact, "pk", None) is None:
        return ""
    rows = dict(addresses.filter(deleted_at__isnull=True).values_list("kind", "province"))
    return str(rows.get("billing") or rows.get("shipping") or "").upper()


class DocumentLocaleResolver:
    def resolve(self, contact: Any = None, organisation: Any = None) -> DocumentLocales:
        org_locale = normalise_locale(
            getattr(organisation, "default_document_locale", None)
            or getattr(organisation, "locale", None)
        )
        choice = contact_choice(contact) if contact is not None else None
        if choice == BILINGUAL:
            primary = org_locale or DEFAULT
            return DocumentLocales(primary, _other(primary), "contact")
        if choice:
            return DocumentLocales(choice, None, "contact")
        if (
            contact is not None
            and getattr(organisation, "qc_contacts_default_fr", True)
            and contact_province(contact) == QUEBEC
        ):
            return DocumentLocales("fr-ca", None, "quebec")
        if org_locale:
            return DocumentLocales(org_locale, None, "organisation")
        return DocumentLocales(DEFAULT, None, "default")


resolver = DocumentLocaleResolver()


def document_locales(contact: Any = None, organisation: Any = None) -> DocumentLocales:
    return resolver.resolve(contact, organisation)


def email_locale(contact: Any = None, organisation: Any = None, override: str | None = None) -> str:
    """The language of an email to ``contact`` (X-02-T41), first match wins:

    1. ``override``: the language picked in the compose dialog (en-ca / fr-ca);
    2. the contact's email language (``Contact.email_language``, X-02-T23);
    3. its documents' language from the resolver above (contact choice → Quebec rule →
       organisation → en-ca). A bilingual contact gets its primary language.

    The sender's interface language never takes part.
    """
    chosen = normalise_locale(override) if override else None
    if chosen in SUPPORTED:
        return chosen
    own = normalise_locale(getattr(contact, "email_language", None) or None)
    if own in SUPPORTED:
        return own
    if organisation is None and contact is not None:
        organisation = getattr(contact, "organisation", None)
    return resolver.resolve(contact, organisation).primary
