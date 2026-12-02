"""E-05-T12 — supplier hint learning (default account / tax code from confirmed corrections).

Acceptance: the second receipt from the same supplier is prefilled — after a person confirms the
first with a corrected account and tax code, the next document of that supplier proposes them
(source "hint"). Also: two confirmations in a row with the same values make the account High, a
different choice restarts the streak, the supplier's default purchase account is the fallback, the
hint is per supplier and per organisation, and the learned tax code still meets the amount check.
"""

from __future__ import annotations

from typing import Any

import pytest

from numo9.capture import services
from numo9.capture.hints import hint_for
from numo9.capture.models import SupplierHint
from numo9.ledger.models import Account
from numo9.tax.resolver import code_for
from numo9.tenancy.context import org_context
from tests.bill_helpers import DAY, bill_books
from tests.capture_helpers import read_item
from tests.item_helpers import rls_flags

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]


def receipt(number: str, *, supplier: str = "Cedar Supply Co.") -> tuple[str, ...]:
    return (
        supplier,
        "1 King St, Toronto ON",
        f"Invoice # {number}",
        f"Date {DAY.isoformat()}",
        "Subtotal $100.00",
        "HST 13% $13.00",
        "TOTAL $113.00",
    )


@pytest.fixture
def books(settings: Any) -> dict[str, Any]:
    settings.NUMO9_CAPTURE_PROVIDER = "fixture"
    made = bill_books()
    with org_context(made["org"]):
        made["meals"] = next(
            a for a in Account.objects.filter(type="expense") if "meal" in a.name.lower()
        )
        made["itc50"] = code_for("purchase.ON.standard.itc50", "purchase", DAY, made["org"])
    assert made["meals"].pk != made["expense"].pk
    return made


def confirm(books: dict[str, Any], job: Any, account: Any, tax_code: Any) -> Any:
    with org_context(books["org"]):
        fields = {f.name: f.value for f in job.fields.all()}
        values = {
            "supplier": books["supplier"].public_id,
            "supplier_contact": books["supplier"],
            "date": DAY,
            "invoice_number": fields["invoice_number"],
            "subtotal": fields["subtotal"],
            "total": fields["total"],
            "account": account.public_id,
            "tax_code": tax_code.public_id,
            "fields": {
                **fields,
                "account": str(account.public_id),
                "tax_code": str(tax_code.public_id),
            },
        }
        # the receipts print the same amount on the same day: confirmed as different bills
        return services.confirm(job, "bill", values, books["owner"], acknowledge_similar=True)


def proposed(books: dict[str, Any], job: Any) -> dict[str, Any]:
    with org_context(books["org"]):
        return {f.name: f for f in job.fields.all()}


def test_the_second_receipt_from_the_same_supplier_is_prefilled(books: dict[str, Any]) -> None:
    org = books["org"]
    first = read_item(org, *receipt("101"), name="first.pdf")
    before = proposed(books, first)
    assert "account" not in before  # nothing learned yet, no supplier default
    assert before["tax_code"].raw_text.startswith("HST 13 %")
    confirm(books, first, books["meals"], books["itc50"])
    with org_context(org):
        first.refresh_from_db()
        corrected = {f.name for f in first.fields.all() if f.corrected}
    assert corrected == {"tax_code"}  # the account was empty, the tax code changed

    second = read_item(org, *receipt("102"), name="second.pdf")
    fields = proposed(books, second)
    assert fields["account"].value == str(books["meals"].public_id)
    assert fields["account"].source == "hint" and fields["account"].band == "medium"
    assert fields["account"].raw_text == f"{books['meals'].code} · {books['meals'].name}"
    assert fields["tax_code"].value == str(books["itc50"].public_id)  # 13 % fits: kept
    assert fields["tax_code"].band == "high"

    confirm(books, second, books["meals"], books["itc50"])
    third = read_item(org, *receipt("103"), name="third.pdf")
    assert proposed(books, third)["account"].band == "high"  # two in a row
    with org_context(org):
        hint = hint_for(books["supplier"])
    assert hint is not None and (hint.streak, hint.confirmations) == (2, 2)
    confirm(books, third, books["expense"], books["itc50"])
    with org_context(org):
        hint = hint_for(books["supplier"])
    assert hint is not None and (hint.streak, hint.account_id) == (1, books["expense"].pk)


def test_the_supplier_default_account_is_the_fallback(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        supplier = books["supplier"]
        supplier.purchase_account = books["meals"]
        supplier.save()
    job = read_item(org, *receipt("201"))
    field = proposed(books, job)["account"]
    assert (field.value, field.source, field.band) == (
        str(books["meals"].public_id),
        "match",
        "medium",
    )


def test_hints_are_per_supplier(books: dict[str, Any]) -> None:
    org = books["org"]
    confirm(books, read_item(org, *receipt("301"), name="a.pdf"), books["meals"], books["itc50"])
    other = read_item(org, *receipt("302", supplier="Maple Hardware Ltd"), name="b.pdf")
    assert "account" not in proposed(books, other)
    with org_context(org):
        assert SupplierHint.objects.count() == 1
    assert rls_flags("capture_supplierhint") == (True, True)
