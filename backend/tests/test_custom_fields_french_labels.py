"""X-02-T44 — custom fields with English and French labels (B-01) and the send-time warning
when a French label is missing.

Checked: a field's label and option labels read in the reader's language, falling back to
English. ``missing_label_warnings`` lists the contact's filled fields whose French label, or
chosen option label, is missing; empty and deleted fields are ignored. The invoice composer
API returns the warning when the email or the invoice is in French, and nothing for an
all-English send. The warning never blocks the send.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client
from django.utils import timezone, translation

from numo9.contacts.custom_fields import missing_label_warnings
from numo9.contacts.models import ContactPerson, CustomFieldDefinition
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.sales_helpers import draft, sales_books

pytestmark = pytest.mark.django_db


def field(org: Any, key: str, labels: dict[str, str], **extra: Any) -> CustomFieldDefinition:
    with org_context(org):
        extra.setdefault("field_type", "text")
        definition = CustomFieldDefinition(organisation=org, key=key, label_i18n=labels, **extra)
        definition.full_clean()
        definition.save()
        return definition


@pytest.fixture
def books() -> dict[str, Any]:
    books = sales_books("Maple Leaf Supply Ltd.")
    books["owner"] = people(books["org"])["owner"]
    org = books["org"]
    field(org, "industry", {"en-ca": "Industry"})
    field(org, "region", {"en-ca": "Sales region", "fr-ca": "Région de vente"})
    field(
        org,
        "tier",
        {"en-ca": "Tier", "fr-ca": "Catégorie"},
        **{
            "field_type": "select",
            "options": [
                {"value": "gold", "labels": {"en-ca": "Gold", "fr-ca": "Or"}},
                {"value": "silver", "labels": {"en-ca": "Silver"}},
            ],
        },
    )
    with org_context(org):
        for province in ("ON", "QC"):
            customer = books["customers"][province]
            customer.custom_fields = {"industry": "Roofing", "region": "Est", "tier": "silver"}
            customer.save()
            ContactPerson.objects.create(
                organisation=org,
                contact=customer,
                first_name="Ana",
                email=f"ap@{province.lower()}.ca",
                include_in_emails=True,
                is_primary=True,
            )
    return books


def test_labels_per_language(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        tier = CustomFieldDefinition.objects.get(key="tier")
        industry = CustomFieldDefinition.objects.get(key="industry")
    with translation.override("fr-ca"):
        assert tier.label == "Catégorie" and industry.label == "Industry"  # falls back to English
    assert tier.option_label("gold", "fr-ca") == "Or"
    assert tier.option_label("silver", "fr-ca") == "Silver"


def test_missing_french_labels_are_listed(books: dict[str, Any]) -> None:
    quebec = books["customers"]["QC"]
    with org_context(books["org"]):
        found = missing_label_warnings(quebec, "fr-ca")
        assert missing_label_warnings(quebec, "en-ca") == []
    assert found == [
        {"key": "industry", "label": "Industry", "missing": ["label"]},
        {"key": "tier", "label": "Tier", "missing": ["option"]},
    ]
    with org_context(books["org"]):
        CustomFieldDefinition.objects.filter(key="industry").update(deleted_at=timezone.now())
        quebec.custom_fields = {"region": "Est", "tier": "gold"}
        quebec.save()
        assert missing_label_warnings(quebec, "fr-ca") == []


def _composer(books: dict[str, Any], province: str) -> tuple[Client, str]:
    kind = f"sales.{province}.standard"
    invoice = approve(draft(books, [("1", "10.00", kind)], province=province), books["owner"])
    client = Client()
    client.force_login(books["owner"])
    return client, f"/api/v1/o/{books['org'].public_id}/invoices/{invoice.public_id}/email"


def test_composer_warns_for_a_french_send(books: dict[str, Any], s3: str) -> None:
    client, base = _composer(books, "QC")  # Quebec customer: French invoice and email
    body = client.get(base).json()
    [warning] = body["warnings"]
    assert warning["code"] == "custom_field_label_missing"
    assert [f["key"] for f in warning["fields"]] == ["industry", "tier"]
    assert "Industry, Tier" in warning["message"]
    sent = client.post(
        base,
        {"to": ["ap@qc.ca"], "subject": body["subject"], "message": body["message"]},
        content_type="application/json",
    )
    assert sent.status_code == 201  # a warning, not a block


def test_no_warning_for_an_english_send(books: dict[str, Any]) -> None:
    client, base = _composer(books, "ON")
    assert client.get(base).json()["warnings"] == []
    assert client.get(f"{base}?language=fr-ca").json()["warnings"]  # French email: warned
