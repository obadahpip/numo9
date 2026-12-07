"""P-05-T06 — evidence pack builder (invoice PDF current revision + revision history, receipt,
emails log, signed engagement if service) and submission to Stripe. Acceptance: evidence uploaded
in test mode.

Covers: Birch Lane disputes invoice 101 after it was revised to 101-1: the checklist lists the
invoice PDF (current revision 101-1), the revision history (2), the receipt (none issued here),
the emails log, the engagement (not a service purchase) and the user's files; a file the user adds
is uploaded at once (and a .exe or an empty file is refused); submitting uploads the invoice PDF
to the connected account and sets the evidence — service_documentation = the invoice, the added
file as uncategorized_file, the revision history and the note as text, customer name — with
submit=true, once; a second submission and a closed dispute are refused. A service bought in the
portal whose engagement letter was signed sends the signed letter as service documentation.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.test import override_settings

from numo9.i18n.errors import CatalogueError
from numo9.payments.events import record_event
from numo9.payments.evidence import add_file, checklist, submit
from numo9.payments.models import PaymentDispute
from numo9.payments.processing import process_event
from numo9.tenancy.context import org_context
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, connect_event
from tests.refund_helpers import paid_online, stripe_dispute

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def opened(books: dict[str, Any], **fields: Any) -> PaymentDispute:
    row, _new = record_event(
        connect_event(
            "charge.dispute.created",
            stripe_dispute(books, **fields),
            account=books["gateway"].stripe_account_id,
        )
    )
    process_event(row.pk)
    with org_context(books["org"]):
        found: PaymentDispute = PaymentDispute.objects.get()
    return found


def test_the_pack_is_uploaded_and_submitted_once() -> None:
    from tests.paylink_helpers import revise_to

    books = paid_online()
    revise_to(books, quantity="11", reason="One more hour")  # 101 → 101-1 (after the payment)
    dispute = opened(books)
    items = {item["key"]: item for item in checklist(dispute)}
    assert list(items) == ["invoice", "revisions", "receipt", "emails", "engagement", "files"]
    assert items["invoice"]["available"] and items["invoice"]["label"].endswith("-1")
    assert items["revisions"]["available"] and items["revisions"]["label"].endswith("(2)")
    assert items["receipt"]["available"] is False
    assert items["engagement"]["available"] is False
    with pytest.raises(CatalogueError) as bad:
        add_file(dispute, "tool.exe", b"MZ")
    assert bad.value.get_codes() == "payments.dispute.file_refused"
    added = add_file(dispute, "delivery-photo.png", b"\x89PNG fake")
    assert added["file"].startswith("file_fake")
    row = submit(dispute, books["owner"], note="The customer approved the work by email.")
    uploads = [p for c, p in FakeConnectGateway.calls if c == "upload_file"]
    assert [p["filename"] for p in uploads] == ["delivery-photo.png", "invoice-INV-0001-1.pdf"]
    assert {p["account"] for p in uploads} == {books["gateway"].stripe_account_id}
    invoice_file = next(f for f in FakeConnectGateway.files if f["filename"].startswith("invoice-"))
    assert invoice_file["content"].startswith(b"%PDF")
    [(call, params)] = [(c, p) for c, p in FakeConnectGateway.calls if c == "update_dispute"]
    evidence = params["evidence"]
    assert params["dispute"] == "dp_birch000001" and params["submit"] is True
    assert evidence["service_documentation"] == invoice_file["id"]
    assert evidence["uncategorized_file"] == added["file"]
    assert "One more hour" in evidence["uncategorized_text"]
    assert "approved the work" in evidence["uncategorized_text"]
    assert evidence["customer_name"] == books["customer"].display_name
    assert row.evidence_submitted_at is not None and row.evidence["files"]["invoice"]
    with pytest.raises(CatalogueError) as twice:
        submit(row, books["owner"])
    assert twice.value.get_codes() == "payments.dispute.already_submitted"


def test_a_closed_dispute_takes_no_evidence() -> None:
    books = paid_online()
    dispute = opened(books, status="under_review")
    with pytest.raises(CatalogueError) as closed:
        submit(dispute, books["owner"])
    assert closed.value.get_codes() == "payments.dispute.not_open"


def test_a_service_purchase_sends_the_signed_letter(
    s3: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from numo9.orgsettings.service import get_settings
    from numo9.payments.checkout import start_checkout
    from numo9.payments.models import ServicePurchase
    from numo9.practice import catalogue
    from numo9.practice.letters import save_template
    from numo9.practice.signature_flow import current_letter, sign
    from numo9.tenancy.context import practice_context
    from tests.shop_helpers import DAY, ShopWorld, checkout_event

    monkeypatch.setattr(catalogue, "today", lambda: DAY)
    w = ShopWorld()
    with org_context(w.maple):
        settings_row = get_settings(w.maple)
        settings_row.service_purchase_bills = False
        settings_row.save()
    save_template(w.firm, "Our letter", "We agree to {services}.", "Nous convenons : {services}.")
    purchase = start_checkout(w.year_end, w.maple, w.ana)
    checkout_event(w, purchase)
    with practice_context(w.firm):
        purchase = ServicePurchase.objects.get(pk=purchase.pk)
        letter = current_letter(purchase.engagement)
    sign(letter, user=w.ana, consent=True)  # type: ignore[arg-type]
    payment = purchase.online_payment
    books = {"org": w.books, "gateway": w.gateway, "payment": payment, "charge": ""}
    row, _new = record_event(
        connect_event(
            "charge.dispute.created",
            stripe_dispute(books, charge="", amount=209050),
            account=w.gateway.stripe_account_id,
        )
    )
    process_event(row.pk)
    with org_context(w.books):
        dispute = PaymentDispute.objects.get()
    items = {item["key"]: item for item in checklist(dispute)}
    assert items["engagement"]["available"] is True
    submit(dispute, w.admin_user)
    [params] = [p for c, p in FakeConnectGateway.calls if c == "update_dispute"]
    files = {f["filename"]: f["id"] for f in FakeConnectGateway.files}
    assert params["evidence"]["service_documentation"] == files["engagement-letter-v1.pdf"]
    assert (
        params["evidence"]["uncategorized_file"]
        == files[next(name for name in files if name.startswith("invoice-"))]
    )
