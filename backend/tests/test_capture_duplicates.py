"""E-05-T10 — duplicate check before create (E-02 rules).

Acceptance: a duplicate is blocked with a link to the existing bill — confirming a capture item
whose supplier invoice number is already on a bill of the same supplier creates nothing and names
that bill (number, date, URL). Also: the same number from another supplier is fine, a deleted draft
frees its number, a look-alike (same supplier, ±1 % total, ±10 days) asks for confirmation and is
created once acknowledged, the draft bill gets the document attached and is never posted, and the
item records what the person corrected.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.capture import services
from numo9.capture.models import ReviewStatus
from numo9.files.models import Attachment
from numo9.purchases.models import Bill, BillStatus
from numo9.tenancy.context import org_context
from tests.bill_helpers import DAY, bill, bill_books
from tests.capture_helpers import read_item

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]

RECEIPT = (
    "Cedar Supply Co.",
    "Invoice # 4821",
    f"Date {DAY.isoformat()}",
    "Subtotal $100.00",
    "HST 13% $13.00",
    "TOTAL $113.00",
)


@pytest.fixture
def books(settings: Any) -> dict[str, Any]:
    settings.NUMO9_CAPTURE_PROVIDER = "fixture"
    return bill_books()


def values_for(books: dict[str, Any], job: Any, **changes: Any) -> dict[str, Any]:
    with org_context(books["org"]):
        fields = {f.name: f.value for f in job.fields.all()}
    values = {
        "supplier": books["supplier"].public_id,
        "supplier_contact": books["supplier"],
        "date": DAY,
        "invoice_number": fields.get("invoice_number", ""),
        "currency": "CAD",
        "subtotal": fields.get("subtotal"),
        "total": fields.get("total"),
        "account": books["expense"].public_id,
        "tax_code": fields.get("tax_code"),
        "lines": [],
    }
    values.update(changes)
    kept = dict(fields)
    kept.update({k: str(v) for k, v in changes.items() if k in fields})
    values["fields"] = kept
    return values


def test_a_duplicate_is_blocked_with_a_link_to_the_existing_bill(books: dict[str, Any]) -> None:
    org = books["org"]
    existing = bill(books, [("1", "100")], tax="purchase.ON.standard", supplier_invoice_no="4821")
    job = read_item(org, *RECEIPT)
    with org_context(org):
        before = Bill.objects.count()
        with pytest.raises(services.CaptureDuplicate) as blocked:
            services.confirm(job, "bill", values_for(books, job), books["owner"])
        assert Bill.objects.count() == before
        job.refresh_from_db()
    error = blocked.value
    assert error.code == "capture.duplicate.number" and error.status == 409
    assert error.existing is not None
    assert error.existing["id"] == str(existing.public_id)
    assert error.existing["url"] == f"/o/{org.public_id}/purchases/bills/{existing.public_id}"
    assert "4821" in error.messages[0] and "Cedar Supply Co." in error.messages[0]
    assert job.review_status == ReviewStatus.PENDING  # still in the inbox


def test_the_same_number_from_another_supplier_or_a_deleted_draft_is_fine(
    books: dict[str, Any],
) -> None:
    bill(books, [("1", "500")], supplier="other", supplier_invoice_no="4821")
    removed = bill(books, [("1", "100")], supplier_invoice_no="4821", date=DAY.replace(month=1))
    with org_context(books["org"]):
        removed.soft_delete()
        found = services.duplicates(books["supplier"], "4821", DAY, Decimal("113.00"))
    assert found == {"existing": None, "suspects": []}


def test_a_look_alike_asks_first_then_creates(books: dict[str, Any]) -> None:
    org = books["org"]
    look_alike = bill(books, [("1", "100")], tax="purchase.ON.standard", supplier_invoice_no="77")
    job = read_item(org, *RECEIPT)
    with org_context(org):
        with pytest.raises(services.CaptureDuplicate) as asked:
            services.confirm(job, "bill", values_for(books, job), books["owner"])
        assert asked.value.code == "capture.duplicate.similar"
        assert [s["id"] for s in asked.value.suspects] == [str(look_alike.public_id)]
        job, created = services.confirm(
            job, "bill", values_for(books, job), books["owner"], acknowledge_similar=True
        )
    assert created.supplier_invoice_no == "4821"


def test_confirm_makes_a_draft_with_the_file_attached_and_logs_corrections(
    books: dict[str, Any],
) -> None:
    org = books["org"]
    job = read_item(org, *RECEIPT)
    with org_context(org):
        job, created = services.confirm(
            job, "bill", values_for(books, job, invoice_number="4821-A"), books["owner"]
        )
        created.refresh_from_db()
        line = created.lines.get()
        attached = Attachment.objects.filter(
            document=job.document, object_public_id=created.public_id, deleted_at__isnull=True
        ).exists()
        corrected = {f.name: f.corrected for f in job.fields.all()}
    assert created.status == BillStatus.DRAFT and created.journal_entry_id is None
    assert (created.contact_id, created.date, created.supplier_invoice_no) == (
        books["supplier"].pk,
        DAY,
        "4821-A",
    )
    assert (line.unit_price, line.tax_code.code) == (Decimal("100.0000"), "purchase.ON.standard")
    assert (created.total, created.tax_total) == (Decimal("113.00"), Decimal("13.00"))
    assert attached
    assert (job.review_status, job.created_kind) == (ReviewStatus.CONFIRMED, "bill")
    assert job.created_object_id == created.public_id and job.confirmed_by == books["owner"]
    assert corrected["invoice_number"] is True and corrected["total"] is False
    with org_context(org), pytest.raises(services.CaptureConflict) as again:
        services.confirm(job, "bill", values_for(books, job), books["owner"])
    assert again.value.code == "capture.item.not_pending"
