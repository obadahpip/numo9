"""Y-02-T04 — ``GET /api/v1/mobile/needs-you``: only items the signed-in person may act on —
bills within their A-03 bill limit and never their own, expense claims within their limit and
never their own, tax owing due within 7 days (or overdue), invoices revised by someone else
recently, low-confidence captures — in a deterministic order (type priority, due date, id), with
decimal-string amounts and app deep links; gated / forbidden sources add nothing."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone

from numo9.capture.models import ExtractionJob, JobStatus
from numo9.contacts.models import Address, AddressKind, organisation_today
from numo9.ledger.models import Account
from numo9.purchases import expense_claims as claim_flow
from numo9.purchases.routing import submit
from numo9.rbac.models import ApprovalLimit
from numo9.sales.models import InvoiceRevision
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.auth_helpers import make_user
from tests.bill_helpers import bill, bill_books
from tests.contact_helpers import contact
from tests.expense_helpers import add_line, make_claim
from tests.journal_helpers import document
from tests.sales_helpers import draft
from tests.taxpayment_helpers import obligation

pytestmark = pytest.mark.django_db

URL = "/api/v1/mobile/needs-you"


class NoTax:
    def allows(self, organisation: Any, key: str) -> bool:
        return not key.startswith("tax.")


@pytest.fixture
def books() -> dict[str, Any]:
    books = bill_books()
    org, clerk, owner = books["org"], books["clerk"], books["owner"]
    today = organisation_today(org)
    books["today"] = today
    # Bills by the clerk: the owner (limit 100,000) may approve both, the buyer (5,000) the small.
    books["small"] = submit(
        bill(
            books,
            [("1", "3000.00")],
            user=clerk,
            supplier_invoice_no="S-1",
            due_date=today + dt.timedelta(days=10),
        ),
        clerk,
    )
    books["large"] = submit(
        bill(
            books,
            [("1", "7000.00")],
            user=clerk,
            supplier_invoice_no="L-1",
            due_date=today + dt.timedelta(days=2),
        ),
        clerk,
    )
    # A bill the owner wrote: never theirs to approve.
    books["own"] = submit(
        bill(books, [("1", "50.00")], user=owner, supplier_invoice_no="O-1"), owner
    )
    with org_context(org):
        for user, limit in ((owner, "1000"), (books["buyer"], "50")):
            ApprovalLimit.objects.create(
                user=user, doc_type="expense_claim", max_amount=Decimal(limit)
            )
        receipt = document(org, "bistro.jpg", sha256="ef" * 32)
    claim = make_claim(org, clerk, created_by=clerk, title="Kingston client visit")
    add_line(
        claim,
        merchant="Bistro 21",
        account=books["expense"],
        amount=Decimal("56.50"),
        receipt=receipt,
    )
    books["claim"] = claim_flow.submit(claim, clerk)
    # Taxes: overdue, due in 3 days (both listed), due in 20 days (not yet).
    books["tax_overdue"] = obligation(
        org, due_date=today - dt.timedelta(days=2), natural_key="t:overdue", label="GST/HST Q2"
    )
    books["tax_soon"] = obligation(
        org, due_date=today + dt.timedelta(days=3), natural_key="t:soon", label="GST/HST Q3"
    )
    obligation(org, due_date=today + dt.timedelta(days=20), natural_key="t:later")
    # An invoice revised by the accountant (someone else) yesterday → listed for the owner.
    accountant = make_user("cpa@ledgerpartners.ca", name="Priya CPA")
    OrganisationMember.objects.create(organisation=org, user=accountant, role="admin")
    with org_context(org):
        customer = contact(org, "Lakeview Condos", roles=["customer"])
        Address(
            organisation=org,
            contact=customer,
            kind=AddressKind.BILLING,
            country="CA",
            province="ON",
            city="Toronto",
        ).save()
        revenue = Account.objects.filter(subtype="revenue").order_by("code").first()
    invoice = approve(
        draft(
            {"org": org, "customers": {"ON": customer}, "revenue": revenue},
            [("1", "1000.00", "sales.ON.standard")],
            date=today - dt.timedelta(days=5),
        ),
        owner,
    )
    with org_context(org):
        current = invoice.current_revision
        current.superseded_at = timezone.now()
        current.save()
        InvoiceRevision(
            organisation=org,
            invoice=invoice,
            revision=1,
            number_display=f"{invoice.number}-1",
            reason="Quantity was 10, not 12",
            total=Decimal("1017.00"),
            created_by=accountant,
        ).save()
        books["invoice"] = invoice
        # Captures: one low confidence (listed), one high (not).
        low_doc = document(org, "blurry.jpg", status="clean", mime="image/jpeg")
        high_doc = document(org, "crisp.pdf", status="clean", mime="application/pdf")
        books["low"] = ExtractionJob.objects.create(
            organisation=org,
            document=low_doc,
            status=JobStatus.DONE,
            min_confidence=Decimal("0.410"),
        )
        ExtractionJob.objects.create(
            organisation=org,
            document=high_doc,
            status=JobStatus.DONE,
            min_confidence=Decimal("0.950"),
        )
    books["accountant"] = accountant
    return books


def needs_you(books: dict[str, Any], user: Any) -> dict[str, Any]:
    client = Client()
    client.force_login(user)
    answer = client.get(URL, HTTP_X_NUMO9_ORG=str(books["org"].public_id))
    assert answer.status_code == 200, answer.content[:500]
    body: dict[str, Any] = answer.json()
    return body


def ids(body: dict[str, Any]) -> list[tuple[str, str]]:
    return [(item["type"], item["id"]) for item in body["results"]]


def test_the_owner_sees_everything_they_may_act_on_in_order(books: dict[str, Any]) -> None:
    body = needs_you(books, books["owner"])
    org = books["org"].public_id
    assert ids(body) == [
        ("tax_due", str(books["tax_overdue"].public_id)),  # overdue first
        ("tax_due", str(books["tax_soon"].public_id)),
        ("bill_approval", str(books["large"].public_id)),  # due in 2 days
        ("bill_approval", str(books["small"].public_id)),  # due in 10 days
        ("expense_claim_approval", str(books["claim"].public_id)),
        ("invoice_revised", str(books["invoice"].public_id)),
        ("capture_review", str(books["low"].public_id)),
    ]
    assert body["count"] == 7
    assert body["counts"] == {
        "tax_due": 2,
        "bill_approval": 2,
        "expense_claim_approval": 1,
        "invoice_revised": 1,
        "capture_review": 1,
    }
    assert set(body["sources"].values()) == {"ok"}
    by_id = {item["id"]: item for item in body["results"]}
    large = by_id[str(books["large"].public_id)]
    assert large["amount"] == "7000.00" and large["deep_link"] == (
        f"/org/{org}/bills/{books['large'].public_id}"
    )
    assert large["due_date"] == (books["today"] + dt.timedelta(days=2)).isoformat()
    assert large["meta"]["limit"] == "100000.00"
    overdue = by_id[str(books["tax_overdue"].public_id)]
    assert overdue["overdue"] is True and overdue["amount"] == "1234.56"
    assert overdue["deep_link"].startswith(f"/org/{org}/tax-payments/")
    revised = by_id[str(books["invoice"].public_id)]
    assert revised["subtitle"] == f"{books['invoice'].number}-1"
    assert revised["amount"] == "1017.00"
    assert revised["meta"]["revised_by"] == "Priya CPA"
    assert by_id[str(books["low"].public_id)]["meta"]["confidence"] == "low"
    assert needs_you(books, books["owner"]) == body  # deterministic


def test_limits_and_segregation_of_duties(books: dict[str, Any]) -> None:
    buyer = needs_you(books, books["buyer"])  # bill limit 5,000; claim limit 50
    bills = {i for t, i in ids(buyer) if t == "bill_approval"}
    # the 7,000.00 bill is above their limit; the owner's 50.00 bill is theirs to approve
    assert bills == {str(books["small"].public_id), str(books["own"].public_id)}
    assert buyer["counts"]["expense_claim_approval"] == 0  # 56.50 is above 50.00
    clerk = needs_you(books, books["clerk"])  # wrote the bills, submitted the claim
    assert clerk["counts"]["bill_approval"] == 0
    assert clerk["counts"]["expense_claim_approval"] == 0
    assert str(books["own"].public_id) not in {i for _t, i in ids(needs_you(books, books["owner"]))}
    accountant = needs_you(books, books["accountant"])  # made the revision: nothing to review
    assert accountant["counts"]["invoice_revised"] == 0


def test_an_old_revision_is_not_listed(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        InvoiceRevision.objects.filter(invoice=books["invoice"]).update(
            created_at=timezone.now() - dt.timedelta(days=8)
        )
    assert needs_you(books, books["owner"])["counts"]["invoice_revised"] == 0


def test_roles_without_permission_and_gated_sources(books: dict[str, Any], settings: Any) -> None:
    employee = make_user("emp@refined.ca", name="Emp")
    OrganisationMember.objects.create(organisation=books["org"], user=employee, role="employee")
    body = needs_you(books, employee)
    assert body["results"] == [] and body["count"] == 0
    assert set(body["sources"].values()) == {"forbidden"}
    settings.NUMO9_ENTITLEMENT_RESOLVER = "tests.test_mobile_needs_you.NoTax"
    owner = needs_you(books, books["owner"])
    assert owner["sources"]["tax_due"] == "gated" and owner["counts"]["tax_due"] == 0
    assert owner["counts"]["bill_approval"] == 2


@pytest.mark.tenant_isolation
def test_another_organisation_header_is_404(books: dict[str, Any]) -> None:
    other = Organisation.objects.create(name="Elsewhere Ltd.")
    client = Client()
    client.force_login(books["owner"])
    assert client.get(URL, HTTP_X_NUMO9_ORG=str(other.public_id)).status_code == 404
    assert client.get(URL).status_code == 404
