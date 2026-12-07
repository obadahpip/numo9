"""O-05-T11 — the portal's approvals inbox: approve / reject bills, pay runs, tax payments and
engagements through their own services with the A-03 limits. Acceptance: "$5,001 over limit
refused with message" — a $5,000 bill limit refuses a $5,001 bill with the message naming the
limit; the owner (100,000) approves it. Also: reject needs a reason and sends the bill back to
draft (audited); tax payment rejected = cancelled; an engagement is approved by signing and
declined by an Owner (letter withdrawn); roles without the kind's permission get 403."""

from __future__ import annotations

from typing import Any

import pytest

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.purchases.models import Bill, BillStatus
from numo9.purchases.routing import submit
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.bill_helpers import bill, bill_books
from tests.portal_helpers import browser
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db


def _url(org: Any, kind: str, public_id: Any, action: str) -> str:
    return f"/api/v1/o/{org.public_id}/portal/approvals/{kind}/{public_id}/{action}"


def _waiting(books: dict[str, Any], amount: str) -> Bill:
    made = bill(books, [("1", amount)], user=books["clerk"], supplier_invoice_no=f"S-{amount}")
    return submit(made, books["clerk"])


def test_5001_over_the_limit_is_refused_with_the_message() -> None:
    books = bill_books()
    org = books["org"]
    waiting = _waiting(books, "5001")
    refused = browser(books["buyer"]).post(
        _url(org, "bill", waiting.public_id, "approve"), content_type="application/json"
    )
    assert refused.status_code == 403
    body = refused.json()
    assert body["code"] == "approval.limit_exceeded"
    assert "This bill is for $5,001.00, above your approval limit of $5,000.00." in body["detail"]
    assert body["limit"] == "5000.00" and body["amount"] == "5001.00"
    with org_context(org):
        assert Bill.objects.get(pk=waiting.pk).status == BillStatus.AWAITING_APPROVAL
    # The owner's limit covers it: approved and posted through the E-02 service.
    inbox = browser(books["owner"]).get(f"/api/v1/o/{org.public_id}/portal/approvals").json()
    row = next(r for r in inbox["results"] if r["id"] == str(waiting.public_id))
    assert row["kind"] == "bill" and row["can_approve"] and row["can_reject"] and row["portal"]
    done = browser(books["owner"]).post(
        _url(org, "bill", waiting.public_id, "approve"), content_type="application/json"
    )
    assert done.status_code == 200, done.content
    assert done.json()["status"] == BillStatus.AWAITING_PAYMENT


def test_reject_needs_a_reason_and_sends_the_bill_back() -> None:
    books = bill_books()
    org = books["org"]
    waiting = _waiting(books, "300")
    owner = browser(books["owner"])
    missing = owner.post(
        _url(org, "bill", waiting.public_id, "reject"), content_type="application/json"
    )
    assert missing.status_code == 409 and missing.json()["code"] == "portal.approval.reason"
    sent = owner.post(
        _url(org, "bill", waiting.public_id, "reject"),
        {"reason": "Wrong supplier"},
        content_type="application/json",
    )
    assert sent.status_code == 200 and sent.json()["status"] == "draft"
    with org_context(org):
        again = Bill.objects.get(pk=waiting.pk)
        assert (again.status, again.submitted_by_id) == ("draft", None)
        event = AuditEvent.objects.filter(action="purchases.bill.sent_back").get()
        assert event.changes["reason"] == [None, "Wrong supplier"]
    # The submitter can't send back their own: the clerk has no portal approval anyway.
    clerk = browser(books["clerk"])
    resubmitted = submit(again, books["clerk"])
    own = clerk.post(
        _url(org, "bill", resubmitted.public_id, "reject"),
        {"reason": "mine"},
        content_type="application/json",
    )
    assert own.status_code in (403, 409)


def test_unknown_kinds_and_roles_without_permission() -> None:
    books = bill_books()
    org = books["org"]
    waiting = _waiting(books, "100")
    sales = User.objects.create_user("sales@refined.ca", name="Sal Sales")
    OrganisationMember.objects.create(organisation=org, user=sales, role="sales")
    assert (
        browser(sales)
        .post(_url(org, "bill", waiting.public_id, "approve"), content_type="application/json")
        .status_code
        == 403
    )
    journal = browser(books["owner"]).post(
        _url(org, "journal", waiting.public_id, "approve"), content_type="application/json"
    )
    assert journal.status_code == 409 and journal.json()["code"] == "portal.approval.elsewhere"


def test_a_tax_payment_rejected_is_cancelled() -> None:
    from numo9.taxpayments.models import PaymentStatus, TaxPayment
    from tests.taxpayment_flow_helpers import ready
    from tests.taxpayment_helpers import payment

    ctx = ready()
    org, owner = ctx["org"], ctx["owner"]
    dana = User.objects.create_user("dana@maple.ca", name="Dana Delegate")
    OrganisationMember.objects.create(organisation=org, user=dana, role="accountant_delegate")
    waiting = payment(ctx["obl"], status=PaymentStatus.AWAITING_APPROVAL, initiated_by=dana)
    inbox = browser(owner).get(f"/api/v1/o/{org.public_id}/portal/approvals").json()
    assert [(r["kind"], r["can_approve"]) for r in inbox["results"]] == [("tax_payment", True)]
    done = browser(owner).post(
        _url(org, "tax_payment", waiting.public_id, "reject"),
        {"reason": "Wrong period"},
        content_type="application/json",
    )
    assert done.status_code == 200, done.content
    with org_context(org):
        assert TaxPayment.objects.get(pk=waiting.pk).status == PaymentStatus.CANCELLED


@pytest.fixture
def w(s3: str) -> EngagementWorld:
    return EngagementWorld()


def test_engagement_signing_is_its_approval_and_an_owner_declines(w: EngagementWorld) -> None:
    from numo9.practice.engagements import LineInput, create_engagement
    from numo9.practice.models import EngagementStatus, LetterStatus
    from numo9.practice.signature_flow import send_for_signature

    engagement = create_engagement(w.firm, w.maple, user=w.sam, lines=[LineInput(w.year_end)])
    letter = send_for_signature(engagement, user=w.sam)
    ana = browser(w.ana)
    inbox = ana.get(f"/api/v1/o/{w.maple.public_id}/portal/approvals").json()
    row = next(r for r in inbox["results"] if r["kind"] == "engagement")
    assert row["sign"] is True and row["url"].endswith(f"/documents/sign/{letter.public_id}")
    sign = ana.post(_url(w.maple, "engagement", letter.public_id, "approve"))
    assert sign.status_code == 409 and sign.json()["code"] == "portal.approval.sign"
    clerk = browser(w.clerk).post(
        _url(w.maple, "engagement", letter.public_id, "reject"),
        {"reason": "No"},
        content_type="application/json",
    )
    assert clerk.status_code == 403  # only an owner declines
    declined = ana.post(
        _url(w.maple, "engagement", letter.public_id, "reject"),
        {"reason": "Not this year"},
        content_type="application/json",
    )
    assert declined.status_code == 200, declined.content
    letter.refresh_from_db()
    engagement.refresh_from_db()
    assert letter.status == LetterStatus.WITHDRAWN
    assert engagement.status == EngagementStatus.PROPOSED
