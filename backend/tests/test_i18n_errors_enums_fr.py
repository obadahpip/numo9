"""X-02-T22 — French pass, catch-all: error messages, enumerations and DRF's own messages.

Checked:

- every API error in the error catalogue (numo9.i18n.errors) has a French message with the same
  placeholders (typography over the whole catalogue: X-02-T47);
- every choice label of every numo9 model reads in French, except words written the same in
  both languages (provinces, colours, "Documents", "Description"…) and the admin-only raw KPI
  cost sub-types;
- Django REST framework's built-in validation messages come out in French for fr-ca;
- the backend catalogue has no missing or fuzzy entry left.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from django.apps import apps
from django.utils import translation
from rest_framework import serializers

from numo9.i18n.errors import CATALOGUE

PLACEHOLDER = re.compile(r"%\(\w+\)[sd]")
PO = Path(__file__).resolve().parents[1] / "locale" / "fr_CA" / "LC_MESSAGES" / "django.po"
#: Labels written the same in French (checked by hand in the X-02 pass).
SAME_IN_FRENCH = {
    "Alberta", "Manitoba", "Nunavut", "Ontario", "Saskatchewan", "Yukon", "Commissions",
    "Contact", "Contacts", "Correction", "Cyan", "Date", "Description", "Document", "Documents",
    "Indigo", "JSON Lines", "Magenta", "Note", "Numo9", "Olive", "Orange", "Organisation",
    "Production", "Provinces", "Ratio (×)", "Revenu Québec", "Service", "Services", "Simple",
    "Standard", "Stripe", "Taxable", "Test", "Variable", "Violet", "Volume", "Webhook",
    "WhatsApp",
    # Stacked after X-02: O-06 task priority "Normal" (the same word in French); T-01's import
    # source "Xero" (a brand name).
    "Normal", "Xero",
    # KpiCostAccount.subtype: raw codes, admin only (the API labels them, kpis.costs).
    "amortisation", "cost_of_sales", "operating_expense", "other_expense",
}  # fmt: skip


def both(value: object) -> tuple[str, str]:
    with translation.override("en-ca"):
        english = str(value)
    with translation.override("fr-ca"):
        french = str(value)
    return english, french


def test_error_catalogue_in_french() -> None:
    assert len(CATALOGUE) >= 50
    problems: list[tuple[str, ...]] = []
    for code, error in CATALOGUE.items():
        english, french = both(error.message)
        if french == english and PLACEHOLDER.sub("", english).strip():
            problems.append((code, "English"))
        if sorted(PLACEHOLDER.findall(french)) != sorted(PLACEHOLDER.findall(english)):
            problems.append((code, "placeholders", french))
    assert not problems, problems


def test_choice_labels_in_french() -> None:
    left = set()
    for model in apps.get_models():
        if not model.__module__.startswith("numo9"):
            continue
        for field in model._meta.get_fields():
            for _value, label in getattr(field, "choices", None) or []:
                if isinstance(label, list | tuple):
                    continue
                english, french = both(label)
                if english == french and re.search("[a-z]{3}", english):
                    left.add(english)
    assert left <= SAME_IN_FRENCH, sorted(left - SAME_IN_FRENCH)


def test_drf_messages_in_french() -> None:
    class Form(serializers.Serializer[dict[str, object]]):
        amount = serializers.IntegerField()

    with translation.override("fr-ca"):
        empty = Form(data={})
        assert not empty.is_valid()
        assert str(empty.errors["amount"][0]) == "Ce champ est obligatoire."
        wrong = Form(data={"amount": "x"})
        assert not wrong.is_valid()
        assert str(wrong.errors["amount"][0]) == "Un nombre entier valide est requis."


def test_backend_catalogue_complete() -> None:
    from babel.messages.pofile import read_po

    with PO.open("rb") as handle:
        catalogue = read_po(handle)
    fuzzy = [m.id for m in catalogue if m.id and m.fuzzy]
    empty = [
        m.id
        for m in catalogue
        if m.id and not all(m.string if isinstance(m.string, tuple) else [m.string])
    ]
    assert not fuzzy, fuzzy[:5]
    assert not empty, empty[:5]


pytestmark = pytest.mark.django_db
