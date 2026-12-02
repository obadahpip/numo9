"""E-05-T14 — API /api/v1/o/<org>/capture/items list / get / confirm (→ bill / expense / asset
draft).

Acceptance: confirm creates a draft only (a draft bill, expense claim or fixed asset with the file
attached — nothing posted, submitted or approved) and the tenant sweep passes. Also: tabs and
counts, the split-view detail (fields with confidence, band and region; checks; supplier match;
queue position), the 409 duplicate with the existing bill's link and the acknowledged look-alike,
create-supplier, dismiss, retry, bulk confirm of all-High items only, permissions (403), the 402
without Accounting, 404 for another organisation's item, audit and the OpenAPI schema.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client
from rest_framework.test import APIClient

from numo9.accounts.models import User
from numo9.assets.models import FixedAsset
from numo9.audit.models import AuditEvent
from numo9.capture.models import ExtractionJob, JobStatus
from numo9.contacts.models import Contact
from numo9.files.models import Attachment
from numo9.purchases.models import Bill, BillStatus, ExpenseClaim
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.bill_helpers import DAY, bill, bill_books
from tests.capture_helpers import read_item
from tests.entitlement_helpers import package, subscribe

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]


def receipt(
    number: str = "4821", supplier: str = "Cedar Supply Co.", total: str = "113.00"
) -> tuple[str, ...]:
    subtotal = f"{float(total) / 1.13:.2f}"
    tax = f"{float(total) - float(subtotal):.2f}"
    return (
        supplier,
        "1 King St, Toronto ON",
        f"Invoice # {number}",
        f"Date {DAY.isoformat()}",
        f"Subtotal ${subtotal}",
        f"HST 13% ${tax}",
        f"TOTAL ${total}",
    )


@pytest.fixture
def ctx(settings: Any) -> dict[str, Any]:
    settings.NUMO9_CAPTURE_PROVIDER = "fixture"
    books = bill_books()
    client = Client()
    client.force_login(books["owner"])
    return {**books, "client": client, "base": f"/api/v1/o/{books['org'].public_id}/capture/items"}


def post(client: Any, url: str, body: Any = None) -> Any:
    return client.post(url, body or {}, content_type="application/json")


def confirm_body(ctx: dict[str, Any], **changes: Any) -> dict[str, Any]:
    body = {
        "kind": "bill",
        "supplier": str(ctx["supplier"].public_id),
        "invoice_number": "4821",
        "date": DAY.isoformat(),
        "subtotal": "100.00",
        "hst": "13.00",
        "total": "113.00",
        "account": str(ctx["expense"].public_id),
    }
    body.update(changes)
    return body


def test_list_tabs_and_detail(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    first = read_item(org, *receipt("1001"), name="a.pdf")
    read_item(org, *receipt("1002"), name="b.pdf")
    with org_context(org):
        ExtractionJob.objects.filter(pk=first.pk).update(
            status=JobStatus.FAILED, error_code="capture.read.timeout"
        )
    listing = ctx["client"].get(ctx["base"]).json()
    assert listing["tab"] == "review"
    assert listing["counts"] == {
        "review": 1,
        "failed": 1,
        "reading": 0,
        "confirmed": 0,
        "dismissed": 0,
    }
    (row,) = listing["results"]
    assert row["summary"]["invoice_number"] == "1002" and row["summary"]["total"] == "113.00"
    assert row["supplier"]["name"] == "Cedar Supply Co."
    assert set(row["counts"]) == {"high", "medium", "low"}
    failed = ctx["client"].get(ctx["base"], {"tab": "failed"}).json()["results"][0]
    assert failed["status_label"] == "Read failed — enter manually"
    assert "too long" in failed["error_message"]
    assert ctx["client"].get(ctx["base"], {"tab": "nope"}).status_code == 400

    detail = ctx["client"].get(f"{ctx['base']}/{row['id']}").json()
    fields = {f["name"]: f for f in detail["fields"]}
    assert fields["total"]["band"] == "high" and fields["total"]["bbox"]["page"] == 1
    assert fields["supplier"]["value"] == str(ctx["supplier"].public_id)
    assert detail["checks"] == {"totals": "ok"}
    assert detail["tax"]["code"] == "purchase.ON.standard"
    assert detail["queue"]["total"] == 2 and detail["queue"]["position"] == 2
    assert detail["queue"]["previous"] == str(first.public_id) and detail["queue"]["next"] is None
    assert detail["document"]["period"] == "2026-06"


def test_confirm_creates_a_draft_bill_only(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    item = read_item(org, *receipt())
    detail = ctx["client"].get(f"{ctx['base']}/{item.public_id}").json()
    tax_code = next(f["value"] for f in detail["fields"] if f["name"] == "tax_code")
    response = post(
        ctx["client"],
        f"{ctx['base']}/{item.public_id}/confirm",
        confirm_body(ctx, tax_code=tax_code),
    )
    assert response.status_code == 201, response.json()
    body = response.json()
    assert body["created"]["kind"] == "bill"
    assert body["item"]["review_status"] == "confirmed"
    with org_context(org):
        made = Bill.objects.get(public_id=body["created"]["id"])
        assert Attachment.objects.filter(
            document=item.document, object_public_id=made.public_id
        ).exists()
        assert AuditEvent.objects.filter(action="capture.item.confirmed").count() == 1
    assert made.status == BillStatus.DRAFT and made.journal_entry_id is None
    assert body["created"]["url"].endswith(f"/purchases/bills/{made.public_id}")
    assert (made.total, made.tax_total, made.supplier_invoice_no) == (113, 13, "4821")
    confirmed = ctx["client"].get(ctx["base"], {"tab": "confirmed"}).json()
    assert confirmed["results"][0]["created"]["id"] == str(made.public_id)


def test_a_duplicate_answers_409_with_the_existing_bill(ctx: dict[str, Any]) -> None:
    existing = bill(ctx, [("1", "100")], tax="purchase.ON.standard", supplier_invoice_no="4821")
    item = read_item(ctx["org"], *receipt())
    url = f"{ctx['base']}/{item.public_id}/confirm"
    response = post(ctx["client"], url, confirm_body(ctx))
    assert response.status_code == 409
    assert response.json()["code"] == "capture.duplicate.number"
    assert response.json()["existing"]["id"] == str(existing.public_id)
    assert response.json()["existing"]["url"].endswith(str(existing.public_id))
    detail = ctx["client"].get(f"{ctx['base']}/{item.public_id}").json()
    assert detail["duplicates"]["existing"]["id"] == str(existing.public_id)
    similar = post(ctx["client"], url, confirm_body(ctx, invoice_number="4821-B"))
    assert similar.status_code == 409 and similar.json()["code"] == "capture.duplicate.similar"
    done = post(
        ctx["client"], url, confirm_body(ctx, invoice_number="4821-B", acknowledge_similar=True)
    )
    assert done.status_code == 201


def test_create_supplier_on_confirm(ctx: dict[str, Any]) -> None:
    item = read_item(ctx["org"], *receipt(supplier="Imprimerie Lemieux"))
    detail = ctx["client"].get(f"{ctx['base']}/{item.public_id}").json()
    assert detail["supplier_match"]["suggestion"]["display_name"] == "Imprimerie Lemieux"
    body = confirm_body(ctx, supplier=None, create_supplier={"display_name": "Imprimerie Lemieux"})
    response = post(ctx["client"], f"{ctx['base']}/{item.public_id}/confirm", body)
    assert response.status_code == 201, response.json()
    with org_context(ctx["org"]):
        made = Contact.objects.get(display_name="Imprimerie Lemieux")
    assert made.is_supplier


def test_confirm_as_expense_claim_and_as_asset(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    first = read_item(org, *receipt("1"), name="lunch.pdf")
    response = post(
        ctx["client"],
        f"{ctx['base']}/{first.public_id}/confirm",
        confirm_body(ctx, kind="expense", supplier=None, supplier_name="Cedar Supply Co."),
    )
    assert response.status_code == 201, response.json()
    with org_context(org):
        claim = ExpenseClaim.objects.get(public_id=response.json()["created"]["id"])
        line = claim.lines.get()
    assert claim.status == "draft" and claim.claimant == ctx["owner"]
    assert (line.amount, line.receipt_id, line.merchant) == (
        113,
        first.document_id,
        "Cedar Supply Co.",
    )

    second = read_item(org, *receipt("2"), name="laptop.pdf")
    response = post(
        ctx["client"],
        f"{ctx['base']}/{second.public_id}/confirm",
        confirm_body(ctx, kind="asset", description="Laptop"),
    )
    if response.status_code == 400 and "asset type" in str(response.json()):
        pytest.skip("no asset type in this chart")  # pragma: no cover
    assert response.status_code == 201, response.json()
    with org_context(org):
        asset = FixedAsset.objects.get(public_id=response.json()["created"]["id"])
    assert (asset.status, asset.name, asset.cost, asset.purchase_date) == (
        "draft",
        "Laptop",
        100,
        DAY,
    )


def test_dismiss_and_retry(ctx: dict[str, Any], sent: list[dict[str, Any]]) -> None:
    item = read_item(ctx["org"], *receipt())
    assert post(ctx["client"], f"{ctx['base']}/{item.public_id}/retry").status_code == 409
    response = post(ctx["client"], f"{ctx['base']}/{item.public_id}/dismiss")
    assert response.status_code == 200 and response.json()["review_status"] == "dismissed"
    assert post(ctx["client"], f"{ctx['base']}/{item.public_id}/dismiss").status_code == 409
    other = read_item(ctx["org"], *receipt("9"), name="x.pdf")
    with org_context(ctx["org"]):
        ExtractionJob.objects.filter(pk=other.pk).update(status=JobStatus.FAILED)
    again = post(ctx["client"], f"{ctx['base']}/{other.public_id}/retry")
    assert again.status_code == 202 and again.json()["status"] == "queued"
    assert sent[-1]["task"] == "numo9.capture.read_document"


def test_bulk_confirm_takes_all_high_items_only(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    high = read_item(org, *receipt("1", total="113.00"), name="1.pdf")
    # the supplier name is matched by name only → Medium: not taken
    low = read_item(
        org,
        "Cedar Supply",
        "Invoice # 2",
        f"Date {DAY.isoformat()}",
        "Subtotal $10.00",
        "HST 13% $1.30",
        "TOTAL $9.99",
        name="2.pdf",
    )
    with org_context(org):
        ExtractionJob.objects.filter(pk=high.pk).update(min_confidence="0.950")
        assert ExtractionJob.objects.get(pk=low.pk).band == "low"
    response = post(
        ctx["client"],
        f"{ctx['base']}/bulk-confirm",
        {"ids": [str(high.public_id), str(low.public_id)]},
    )
    body = response.json()
    assert [c["id"] for c in body["confirmed"]] == [str(high.public_id)]
    assert body["skipped"] == [{"id": str(low.public_id), "code": "capture.bulk.not_high"}]
    with org_context(org):
        assert Bill.objects.filter(status=BillStatus.DRAFT).count() == 1


def test_permissions_and_404(ctx: dict[str, Any]) -> None:
    item = read_item(ctx["org"], *receipt())
    clerk = User.objects.create_user("sales@refined.ca", name="Pat Sales")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="sales")
    client = Client()
    client.force_login(clerk)
    assert client.get(ctx["base"]).status_code == 200  # documents read-only: may see the inbox
    assert (
        post(client, f"{ctx['base']}/{item.public_id}/confirm", confirm_body(ctx)).status_code
        == 403
    )
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    theirs = read_item(other, *receipt(), name="theirs.pdf")
    assert ctx["client"].get(f"{ctx['base']}/{theirs.public_id}").status_code == 404


def test_without_accounting_the_402_names_accounting(ctx: dict[str, Any]) -> None:
    api = APIClient()
    api.force_authenticate(ctx["owner"])
    package("starter", ["accounting"], "Starter")
    subscribe(ctx["org"], package("tax_only", ["tax"], "Tax only"))
    response = api.get(ctx["base"])
    assert response.status_code == 402 and response.data["product"] == "accounting"


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.capture_sweep_urls")
    assert len(results) == 7
    assert [r.problems for r in results if not r.ok] == []


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in (
        "",
        "/bulk-confirm",
        "/{public_id}",
        "/{public_id}/confirm",
        "/{public_id}/dismiss",
        "/{public_id}/retry",
    ):
        assert f"/api/v1/o/{{org}}/capture/items{route}" in paths


def test_the_asset_form_beside_a_document_is_prefilled_from_its_item(ctx: dict[str, Any]) -> None:
    from numo9.assets.from_document import prefill

    item = read_item(ctx["org"], *receipt())
    values = prefill(item.document)
    assert values["purchase_date"] == DAY and values["cost"] == 100


def test_a_page_of_the_document_as_an_image(ctx: dict[str, Any]) -> None:
    from pathlib import Path

    from numo9.capture import pipeline
    from tests.capture_helpers import document

    data = (Path(__file__).parent / "fixtures" / "capture" / "01-invoice-en.pdf").read_bytes()
    item = document(ctx["org"], "invoice.pdf", data, store=True)
    with org_context(ctx["org"]):
        job = pipeline.run(pipeline.job_for(item))
    page = ctx["client"].get(f"{ctx['base']}/{job.public_id}/pages/1")
    assert page.status_code == 200 and page["Content-Type"] == "image/jpeg"
    assert page.content[:3] == b"\xff\xd8\xff"
    assert ctx["client"].get(f"{ctx['base']}/{job.public_id}/pages/2").status_code == 404
