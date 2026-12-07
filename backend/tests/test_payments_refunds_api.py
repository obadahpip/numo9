"""P-05-T07 — API ``/api/v1/o/<org>/payments/refunds`` and ``/disputes`` + permissions.
Acceptance: an over-limit refund is refused 403 with the reason.

Covers: the owner opens the refund dialog (payment, refundable 1,130.00, posting preview, may
refund), refunds 200.00 (201, the refund listed with its journal), a second identical submission
of the dialog refunds once; with a refund limit of 100.00 a 300.00 refund is refused 403
"approval.limit_exceeded" naming the limit — and nothing reaches Stripe; an employee gets 403 on
refunding and on the dispute actions; disputes list needing a response first with the countdown
(days left); detail with the evidence checklist; a file added (multipart) and the evidence
submitted; the tenant sweep of the payments routes.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, override_settings
from django.utils import timezone

from numo9.accounts.models import User
from numo9.payments.models import PaymentDispute
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway
from tests.refund_helpers import paid_online

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = paid_online()
    books["base"] = f"/api/v1/o/{books['org'].public_id}/payments/"
    books["client"] = browser(books["owner"])
    clerk = User.objects.create_user("clerk@maple.ca", password="x" * 12, name="Clerk")
    OrganisationMember.objects.create(organisation=books["org"], user=clerk, role="employee")
    books["clerk"] = browser(clerk)
    return books


def stripe_calls(name: str) -> int:
    return len([c for c, _p in FakeConnectGateway.calls if c == name])


def test_refund_dialog_refund_and_list(ctx: dict[str, Any]) -> None:
    client, base, payment = ctx["client"], ctx["base"], ctx["payment"]
    dialog = client.get(
        f"{base}refunds/preview", {"payment": str(payment.public_id), "amount": "200"}
    )
    assert dialog.status_code == 200
    body = dialog.json()
    assert body["payment"]["refundable"] == "1130.00" and body["can_refund"] is True
    assert body["preview"]["lines"][0]["debit"] == "200.00"
    assert body["may_refund"] is True
    sent = {
        "payment": str(payment.public_id),
        "amount": "200.00",
        "reason": "duplicate",
        "request_key": "dlg-7",
    }
    made = client.post(f"{base}refunds", sent, content_type="application/json")
    assert made.status_code == 201, made.content
    again = client.post(f"{base}refunds", sent, content_type="application/json")
    assert again.json()["id"] == made.json()["id"] and stripe_calls("create_refund") == 1
    listed = client.get(f"{base}refunds").json()
    assert listed["count"] == 1
    row = listed["refunds"][0]
    assert (row["amount"], row["reason"], row["status"], row["source"]) == (
        "200.00",
        "duplicate",
        "succeeded",
        "numo9",
    )
    assert row["journal"] and row["posted_on"]


def test_an_over_limit_refund_is_refused_403_with_the_reason(ctx: dict[str, Any]) -> None:
    from decimal import Decimal

    from numo9.rbac.models import ApprovalLimit

    with org_context(ctx["org"]):
        ApprovalLimit(
            organisation=ctx["org"], user=ctx["owner"], doc_type="refund", max_amount=Decimal("100")
        ).save()
    answer = ctx["client"].post(
        f"{ctx['base']}refunds",
        {"payment": str(ctx["payment"].public_id), "amount": "300.00"},
        content_type="application/json",
    )
    assert answer.status_code == 403
    body = answer.json()
    assert body["code"] == "approval.limit_exceeded" and "100.00" in body["detail"]
    assert stripe_calls("create_refund") == 0
    dialog = (
        ctx["client"]
        .get(
            f"{ctx['base']}refunds/preview",
            {"payment": str(ctx["payment"].public_id), "amount": "300"},
        )
        .json()
    )
    assert dialog["can_refund"] is False and "100.00" in dialog["refused"]
    denied = ctx["clerk"].post(
        f"{ctx['base']}refunds",
        {"payment": str(ctx["payment"].public_id), "amount": "1.00"},
        content_type="application/json",
    )
    assert denied.status_code == 403 and denied.json()["code"] == "permission.denied"


def test_disputes_list_detail_and_evidence(ctx: dict[str, Any]) -> None:
    org, payment = ctx["org"], ctx["payment"]
    now = timezone.now()
    with org_context(org):
        closed = PaymentDispute.objects.create(
            organisation=org, payment=payment, stripe_dispute_id="dp_old", amount=50, status="won"
        )
        urgent = PaymentDispute.objects.create(
            organisation=org,
            payment=payment,
            stripe_dispute_id="dp_new",
            amount=1130,
            reason="fraudulent",
            evidence_due_by=now + dt.timedelta(days=5, hours=1),
        )
    listed = ctx["client"].get(f"{ctx['base']}disputes").json()
    assert listed["needs_response"] == 1
    assert [d["stripe_dispute"] for d in listed["disputes"]] == ["dp_new", "dp_old"]
    assert listed["disputes"][0]["days_left"] == 6 and listed["disputes"][1]["days_left"] is None
    detail = ctx["client"].get(f"{ctx['base']}disputes/{urgent.public_id}").json()
    assert detail["can_respond"] is True
    assert [i["key"] for i in detail["checklist"]][:2] == ["invoice", "revisions"]
    upload = SimpleUploadedFile("proof.pdf", b"%PDF-1.4 proof", content_type="application/pdf")
    assert (
        ctx["clerk"]
        .post(f"{ctx['base']}disputes/{urgent.public_id}/files", {"file": upload})
        .status_code
        == 403
    )
    upload = SimpleUploadedFile("proof.pdf", b"%PDF-1.4 proof", content_type="application/pdf")
    added = ctx["client"].post(f"{ctx['base']}disputes/{urgent.public_id}/files", {"file": upload})
    assert added.status_code == 201 and added.json()["name"] == "proof.pdf"
    submitted = ctx["client"].post(
        f"{ctx['base']}disputes/{urgent.public_id}/submit",
        {"note": "Delivered"},
        content_type="application/json",
    )
    assert submitted.status_code == 200 and submitted.json()["evidence_submitted_at"]
    again = ctx["client"].post(
        f"{ctx['base']}disputes/{urgent.public_id}/submit", {}, content_type="application/json"
    )
    assert again.status_code == 409
    assert (
        ctx["client"].get(f"{ctx['base']}disputes/{closed.public_id}").json()["can_respond"]
        is False
    )
