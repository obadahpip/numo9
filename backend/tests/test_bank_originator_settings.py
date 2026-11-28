"""E-06-T03 — EFT originator settings on a bank account and supplier bank details: the originator
ID and account numbers are encrypted at rest (the database holds only ``n9e1:…``) and masked in
the audit log; values are cleaned and checked against the CPA 005 layout; the clearing account is
a Clearing bank account; what is missing for a file is listed; a supplier without details is
excluded from EFT with the reason."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import connection

from numo9.audit.models import AuditEvent
from numo9.banking.services import create_bank_account
from numo9.purchases import originators
from numo9.purchases.models import BankOriginatorSettings, SupplierBankDetails
from numo9.tenancy.context import org_context
from tests.payment_helpers import payment_books

pytestmark = pytest.mark.django_db

VALUES = {
    "originator_id": "ab12 345 678",
    "data_centre": "00310",
    "short_name": "REFINED INT",
    "long_name": "Refined Interiors Inc.",
    "return_institution": "003",
    "return_transit": "12345",
    "return_account": "1234-567",
}


@pytest.fixture
def books() -> dict[str, Any]:
    return payment_books()


def raw(table: str, column: str, pk: int) -> str:
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT {column} FROM {table} WHERE id = %s", [pk])  # noqa: S608
        value: str = cursor.fetchone()[0]
        return value


def test_fields_encrypted_at_rest_and_masked_in_audit(books: dict[str, Any]) -> None:
    row = originators.save_originator(books["bank"], VALUES, books["owner"])
    with org_context(books["org"]):
        again = BankOriginatorSettings.objects.get(pk=row.pk)
        assert (again.originator_id, again.return_account) == ("AB12345678", "1234567")
        stored_id = raw("purchases_bankoriginatorsettings", "originator_id", row.pk)
        stored_account = raw("purchases_bankoriginatorsettings", "return_account", row.pk)
        assert stored_id.startswith("n9e1:") and "AB12345678" not in stored_id
        assert stored_account.startswith("n9e1:") and "1234567" not in stored_account
        event = AuditEvent.objects.filter(object_id=str(row.public_id)).latest("pk")
    assert "AB12345678" not in str(event.changes) and "1234567" not in str(event.changes)
    assert originators.ready_for_eft(again) == []


def test_values_checked_against_the_layout(books: dict[str, Any]) -> None:
    for field, bad in (
        ("originator_id", "SHORT"),
        ("data_centre", "31"),
        ("short_name", "X" * 16),
        ("return_institution", "03"),
        ("return_account", "1" * 13),
    ):
        with pytest.raises(originators.OriginatorRefused) as refused:
            originators.save_originator(books["bank"], {field: bad}, books["owner"])
        assert refused.value.code == f"purchases.originator.{field}"
    row = originators.save_originator(books["bank"], {"short_name": "ACME"}, books["owner"])
    assert "originator_id" in originators.ready_for_eft(row)
    assert originators.ready_for_eft(None)


def test_clearing_account_must_be_a_clearing_account(books: dict[str, Any]) -> None:
    savings = create_bank_account(books["org"], type="savings", display_name="Reserve")
    with pytest.raises(originators.OriginatorRefused):
        originators.save_originator(books["bank"], {"eft_clearing_account": savings})
    clearing = create_bank_account(books["org"], type="clearing", display_name="EFT clearing")
    row = originators.save_originator(
        books["bank"], {"eft_clearing_account": str(clearing.public_id)}, books["owner"]
    )
    assert row.eft_clearing_account == clearing


def test_supplier_bank_details_encrypted_masked_and_exclusion(books: dict[str, Any]) -> None:
    supplier = books["supplier"]
    with org_context(books["org"]):
        assert originators.eft_exclusion(supplier) == "No bank details for EFT on the supplier."
    with pytest.raises(originators.OriginatorRefused) as refused:
        originators.save_supplier_bank(supplier, "1", "12345", "123")
    assert refused.value.code == "purchases.supplier_bank.institution"
    row = originators.save_supplier_bank(supplier, "004", "54321", "000123456789", books["owner"])
    with org_context(books["org"]):
        assert SupplierBankDetails.objects.get(pk=row.pk).masked == "••••6789"
        assert raw("purchases_supplierbankdetails", "account_number", row.pk).startswith("n9e1:")
        assert originators.eft_exclusion(supplier) is None
