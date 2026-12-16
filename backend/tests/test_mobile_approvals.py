"""Y-02-T24…T27 — the mobile Approvals tab's API:

- ``GET /api/v1/mobile/approvals`` lists **every** bill awaiting approval for a bill approver —
  over their A-03 limit too — with why they can't approve it (``self``, ``not_routed``,
  ``no_limit``, ``limit``), the duplicate suspects and the PO match status; and the submitted
  expense claims with ``self`` for the person's own claim;
- ``GET /api/v1/mobile/approvals/bills/<id>`` — one bill's row and its history (the rejection
  reason included); another organisation's bill → 404;
- ``POST /api/v1/o/<org>/bills/<id>/reject`` — back to Draft with a required reason; never by
  the writer; already decided → ``purchases.bill.not_awaiting_approval``.
- The approve endpoint is the authority: a $5,000-limit approver is refused a $5,001.00 bill
  (403 ``approval.limit_exceeded``) and the writer their own bill
  (``purchases.bill.self_approval``).
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.purchases import expense_claims as claim_flow
from numo9.purchases.models import BillStatus
from numo9.purchases.routing import submit
from numo9.rbac.models import ApprovalLimit
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill, bill_books
from tests.expense_helpers import add_line, make_claim
from tests.journal_helpers import document

pytestmark = pytest.mark.django_db

URL = "/api/v1/mobile/approvals"


@pytest.fixture
def books() -> dict[str, Any]:
    books = bill_books()
    org, clerk, owner = books["org"], books["clerk"], books["owner"]
    # The buyer's bill limit is $5,000.00 (bill_books); the owner's $100,000.00.
    books["within"] = submit(
        bill(books, [("1", "5000.00")], user=clerk, supplier_invoice_no="W-1"), clerk
    )
    books["over"] = submit(
        bill(books, [("1", "5001.00")], user=clerk, supplier_invoice_no="O-1"), clerk
    )
    books["own"] = submit(
        bill(books, [("1", "50.00")], user=books["buyer"], supplier_invoice_no="B-1"),
        books["buyer"],
    )
    # A look-alike of "within": same supplier, same total, a few days apart → duplicate suspect.
    bill(books, [("1", "5000.00")], user=clerk, supplier_invoice_no="W-2")
    with org_context(org):
        for user, limit in ((owner, "1000"), (books["buyer"], "1000")):
            ApprovalLimit.objects.create(
                user=user, doc_type="expense_claim", max_amount=Decimal(limit)
            )
        receipt = document(org, "taxi.jpg", sha256="ab" * 32)
    claim = make_claim(org, books["buyer"], created_by=books["buyer"], title="Ottawa visit")
    add_line(
        claim,
        merchant="Taxi Co",
        account=books["expense"],
        amount=Decimal("42.00"),
        receipt=receipt,
    )
    books["claim"] = claim_flow.submit(claim, books["buyer"])
    return books


def client_for(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


def get(books: dict[str, Any], user: Any, url: str = URL) -> Any:
    return client_for(user).get(url, HTTP_X_NUMO9_ORG=str(books["org"].public_id))


def rows(body: dict[str, Any], section: str) -> dict[str, dict[str, Any]]:
    return {row["id"]: row for row in body[section]["results"]}


def test_a_5000_limit_approver_sees_the_5001_bill_blocked_by_the_limit(
    books: dict[str, Any],
) -> None:
    answer = get(books, books["buyer"])
    assert answer.status_code == 200, answer.content[:400]
    body = answer.json()
    section = body["bills"]
    assert section["state"] == "ok" and section["limit"] == "5000.00" and section["count"] == 3
    by_id = rows(body, "bills")
    within = by_id[str(books["within"].public_id)]
    over = by_id[str(books["over"].public_id)]
    own = by_id[str(books["own"].public_id)]
    assert within["can_approve"] is True and within["blocked"] is None
    assert within["amount"] == "5000.00" and within["supplier"]["name"]
    assert within["duplicates"] >= 1 and within["duplicate_message"]
    assert within["match"] == "none" and within["purchase_order"] is None
    assert over["can_approve"] is False and over["blocked"] == "limit"
    assert over["amount"] == "5001.00" and over["limit"] == "5000.00"
    assert own["blocked"] == "self" and own["mine"] is True
    assert within["deep_link"] == (f"/org/{books['org'].public_id}/bills/{within['id']}")


def test_the_buyers_own_claim_is_listed_as_theirs_and_the_owner_may_approve_it(
    books: dict[str, Any],
) -> None:
    claim_id = str(books["claim"].public_id)
    mine = rows(get(books, books["buyer"]).json(), "expense_claims")[claim_id]
    assert mine["blocked"] == "self" and mine["can_approve"] is False
    assert mine["receipts"] == 1 and mine["amount"] == "42.00"
    theirs = rows(get(books, books["owner"]).json(), "expense_claims")[claim_id]
    assert theirs["can_approve"] is True and theirs["claimant"]["name"]


def test_without_a_limit_the_bill_is_blocked_no_limit(books: dict[str, Any]) -> None:
    body = get(books, books["clerk"]).json()  # an admin with no bill limit, wrote the two bills
    by_id = rows(body, "bills")
    assert by_id[str(books["within"].public_id)]["blocked"] == "self"
    assert by_id[str(books["own"].public_id)]["blocked"] == "no_limit"
    assert body["bills"]["limit"] is None


def test_sections_query_keeps_one_list(books: dict[str, Any]) -> None:
    body = get(books, books["owner"], f"{URL}?sections=bills").json()
    assert "bills" in body and "expense_claims" not in body


def test_the_approve_endpoint_refuses_5001_to_the_5000_approver_and_the_writer(
    books: dict[str, Any],
) -> None:
    org = books["org"].public_id
    over = client_for(books["buyer"]).post(
        f"/api/v1/o/{org}/bills/{books['over'].public_id}/approve",
        {},
        content_type="application/json",
    )
    assert over.status_code == 403
    assert over.json()["code"] == "approval.limit_exceeded"
    own = client_for(books["buyer"]).post(
        f"/api/v1/o/{org}/bills/{books['own'].public_id}/approve",
        {},
        content_type="application/json",
    )
    assert own.status_code == 400 and own.json()["code"] == "purchases.bill.self_approval"


def reject(books: dict[str, Any], user: Any, target: Any, reason: str) -> Any:
    return client_for(user).post(
        f"/api/v1/o/{books['org'].public_id}/bills/{target.public_id}/reject",
        {"reason": reason},
        content_type="application/json",
    )


def test_reject_sends_the_bill_back_to_draft_with_the_reason_in_its_history(
    books: dict[str, Any],
) -> None:
    answer = reject(books, books["owner"], books["over"], "  Wrong supplier  ")
    assert answer.status_code == 200, answer.content[:400]
    assert answer.json()["status"] == BillStatus.DRAFT
    books["over"].refresh_from_db()
    assert books["over"].status == BillStatus.DRAFT and books["over"].submitted_at is None
    detail = get(books, books["owner"], f"{URL}/bills/{books['over'].public_id}").json()
    assert detail["approval"] is None  # not awaiting approval any more
    rejected = [e for e in detail["history"] if e["verb"] == "rejected"]
    assert rejected and rejected[0]["reason"] == "Wrong supplier"
    assert rejected[0]["actor"]
    # Already decided: a second reject (or approve) is refused with a stable code.
    again = reject(books, books["owner"], books["over"], "Again")
    assert again.status_code == 400
    assert again.json()["code"] == "purchases.bill.not_awaiting_approval"


def test_reject_needs_a_reason_and_never_by_the_writer(books: dict[str, Any]) -> None:
    empty = reject(books, books["owner"], books["within"], "   ")
    assert empty.status_code == 400 and empty.json()["code"] == "purchases.bill.reason_required"
    own = reject(books, books["buyer"], books["own"], "Changed my mind")
    assert own.status_code == 400 and own.json()["code"] == "purchases.bill.self_approval"


def test_the_bill_detail_row_and_an_unknown_bill(books: dict[str, Any]) -> None:
    detail = get(books, books["buyer"], f"{URL}/bills/{books['over'].public_id}").json()
    assert detail["approval"]["blocked"] == "limit"
    assert "submitted" in [e["verb"] for e in detail["history"]]
    # Unknown here (another organisation's bills are the tenant sweep's: mobile manifest).
    missing = get(books, books["owner"], f"{URL}/bills/{uuid.uuid4()}")
    assert missing.status_code == 404
