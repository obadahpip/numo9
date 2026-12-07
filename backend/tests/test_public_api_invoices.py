"""W-01-T15 — invoices through the public API: draft → approve (posted 101), read with
``ETag: "v<version>"``; a change to a posted invoice through the API creates **revision 101-1**
via D-03b (journal reversed and re-posted, never mutated); a stale ``If-Match`` → **412**, none →
**428**; revisions listed; void; drafts edited in place."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.ledger.models import Account
from numo9.sales.models import Invoice, InvoiceRevision
from numo9.tax.models import TaxCode
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.public_api_helpers import bearer, issue_key
from tests.sales_helpers import DAY, sales_books

pytestmark = pytest.mark.django_db

BASE = "/api/public/v1/invoices"


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = sales_books()
    who = people(books["org"])
    _key, plain = issue_key(
        books["org"], ["accounting:read", "accounting:write"], created_by=who["owner"]
    )
    with org_context(books["org"]):
        hst = TaxCode.objects.filter(code="sales.ON.standard").order_by("-version").first()
        revenue = Account.objects.filter(subtype="revenue").order_by("code").first()
    assert hst is not None and revenue is not None
    return {**books, **who, "plain": plain, "hst": hst, "revenue_account": revenue}


def call(ctx: dict[str, Any], verb: str, path: str = "", body: Any = None, **headers: str) -> Any:
    kwargs: dict[str, Any] = {"headers": {**bearer(ctx["plain"]), **headers}}
    if body is not None:
        kwargs.update(data=body, content_type="application/json")
    return getattr(Client(), verb)(f"{BASE}{path}", **kwargs)


def lines(ctx: dict[str, Any], quantity: str = "10") -> list[dict[str, Any]]:
    return [
        {
            "description": "Design hours",
            "quantity": quantity,
            "unit_price": "100.00",
            "account": str(ctx["revenue_account"].public_id),
            "tax_code": str(ctx["hst"].public_id),
        }
    ]


def draft_body(ctx: dict[str, Any], quantity: str = "10") -> dict[str, Any]:
    return {
        "customer": str(ctx["customers"]["ON"].public_id),
        "date": DAY.isoformat(),
        "lines": lines(ctx, quantity),
    }


def posted(ctx: dict[str, Any]) -> dict[str, Any]:
    created = call(ctx, "post", body=draft_body(ctx))
    assert created.status_code == 201, created.content
    approved = call(ctx, "post", f"/{created.json()['id']}/approve")
    assert approved.status_code == 200, approved.content
    body: dict[str, Any] = approved.json()
    return body


def test_draft_create_edit_and_approve(ctx: dict[str, Any]) -> None:
    created = call(ctx, "post", body=draft_body(ctx))
    assert created.status_code == 201, created.content
    draft = created.json()
    assert draft["status"] == "draft" and draft["total"] == "1130.00" and draft["number"] == ""
    assert created["ETag"] == f'"v{draft["version"]}"'
    edited = call(
        ctx, "patch", f"/{draft['id']}", draft_body(ctx, "5"), **{"If-Match": created["ETag"]}
    )
    assert edited.status_code == 200 and edited.json()["total"] == "565.00"
    stale = call(
        ctx, "patch", f"/{draft['id']}", draft_body(ctx, "4"), **{"If-Match": created["ETag"]}
    )
    assert stale.status_code == 412 and stale.json()["etag"] == edited["ETag"]
    approved = call(ctx, "post", f"/{draft['id']}/approve").json()
    assert approved["status"] == "approved" and approved["number"]
    assert approved["number_display"] == approved["number"] and approved["revision"] == 0


def test_patch_on_posted_invoice_creates_revision_101_1(ctx: dict[str, Any]) -> None:
    invoice = posted(ctx)
    number = invoice["number"]
    tag = call(ctx, "get", f"/{invoice['id']}")["ETag"]
    with org_context(ctx["org"]):
        stored = Invoice.objects.get(public_id=invoice["id"])
        first_journal = stored.journal_entry_id
    change = {"reason": "Nine hours, not ten", "lines": lines(ctx, "9")}
    revised = call(ctx, "patch", f"/{invoice['id']}", change, **{"If-Match": tag})
    assert revised.status_code == 200, revised.content
    body = revised.json()
    assert body["number_display"] == f"{number}-1" and body["revision"] == 1
    assert body["number"] == number and body["total"] == "1017.00"
    assert revised["ETag"] != tag
    with org_context(ctx["org"]):
        revisions = list(
            InvoiceRevision.objects.filter(invoice__public_id=invoice["id"]).order_by("revision")
        )
        assert [r.revision for r in revisions] == [0, 1]
        assert revisions[0].superseded_at is not None  # the original kept, superseded
        assert revisions[1].journal_reversal is not None  # reversal + re-post, not a mutation
        assert Invoice.objects.get(public_id=invoice["id"]).journal_entry_id != first_journal
    # The same stale tag again → 412, nothing written.
    stale = call(ctx, "patch", f"/{invoice['id']}", change, **{"If-Match": tag})
    assert stale.status_code == 412 and stale.json()["code"] == "precondition_failed"
    missing = call(ctx, "patch", f"/{invoice['id']}", change)
    assert missing.status_code == 428 and missing.json()["code"] == "precondition_required"
    listed = call(ctx, "get", f"/{invoice['id']}/revisions").json()
    assert [(r["revision"], r["current"]) for r in listed["revisions"]] == [(1, True), (0, False)]


def test_explicit_revision_endpoint_and_void(ctx: dict[str, Any]) -> None:
    invoice = posted(ctx)
    tag = call(ctx, "get", f"/{invoice['id']}")["ETag"]
    created = call(
        ctx,
        "post",
        f"/{invoice['id']}/revisions",
        {"reason": "Eight hours", "lines": lines(ctx, "8")},
        **{"If-Match": tag},
    )
    assert created.status_code == 201, created.content
    assert created.json()["revision"]["number_display"] == f"{invoice['number']}-1"
    assert created.json()["invoice"]["total"] == "904.00"
    unexplained = call(
        ctx,
        "post",
        f"/{invoice['id']}/revisions",
        {"reason": "", "lines": lines(ctx, "7")},
        **{"If-Match": created["ETag"]},
    )
    assert unexplained.status_code == 400
    voided = call(ctx, "post", f"/{invoice['id']}/void", {"reason": "Duplicate"})
    assert voided.status_code == 200 and voided.json()["status"] == "void"


def test_list_filters_by_status_and_contact(ctx: dict[str, Any]) -> None:
    invoice = posted(ctx)
    call(ctx, "post", body=draft_body(ctx))
    drafts = call(ctx, "get", "?status=draft").json()["data"]
    assert len(drafts) == 1 and drafts[0]["status"] == "draft"
    mine = call(ctx, "get", f"?contact_id={ctx['customers']['ON'].public_id}").json()["data"]
    assert {row["id"] for row in mine} >= {invoice["id"]}
    other = call(ctx, "get", f"?contact_id={ctx['customers']['BC'].public_id}").json()["data"]
    assert other == []
