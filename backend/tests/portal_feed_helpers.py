"""The "What needs you" fixture (O-05-T03 … T05): EngagementWorld's Maple & Pine Supply Co.
(owner Ana, sales clerk Cal, accountant Sam of Lakeview CPA) with books and one pending item of
every source: an engagement letter to sign, a tax payment awaiting approval, a bill awaiting
approval, a document request with items to send, two bills to pay soon, a trial ending in 3 days.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.utils import timezone

from numo9.accounts.models import User
from numo9.entitlements.models import SubscriptionStatus
from numo9.ledger.models import Account
from numo9.ledger.template import load_template
from numo9.practice.engagements import LineInput, create_engagement
from numo9.practice.signature_flow import send_for_signature
from numo9.purchases import bill_posting
from numo9.purchases.routing import submit
from numo9.rbac.models import ApprovalLimit
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.bill_helpers import bill
from tests.contact_helpers import contact
from tests.entitlement_helpers import subscribe
from tests.practice_helpers import EngagementWorld
from tests.request_helpers import sent
from tests.taxpayment_helpers import obligation, payment

TODAY = dt.date(2026, 12, 6)


def feed_world(w: EngagementWorld) -> dict[str, Any]:
    org = w.maple
    load_template(org, "ON")
    dana = User.objects.create_user("dana@mapleandpine.ca", name="Dana Buyer")
    OrganisationMember.objects.create(organisation=org, user=dana, role="admin")
    with org_context(org):
        for doc_type, amount in (("bill", "100000"), ("tax_payment", "9000")):
            ApprovalLimit.objects.create(
                organisation=org, user=w.ana, doc_type=doc_type, max_amount=Decimal(amount)
            )
        expense = Account.objects.filter(type="expense").order_by("code").first()
        supplier = contact(org, "Cedar Supply Co.", roles=["supplier"])
    books = {"org": org, "supplier": supplier, "expense": expense}
    # Two bills to pay: one overdue, one due in 3 days; a third due in a month is not "soon".
    for n, (due, amount) in enumerate(
        (
            (TODAY - dt.timedelta(days=2), "400"),
            (TODAY + dt.timedelta(days=3), "250"),
        )
    ):
        posted = bill(
            books,
            [("1", amount)],
            date=TODAY - dt.timedelta(days=20),
            due_date=due,
            supplier_invoice_no=f"C-{n}",
        )
        bill_posting.approve(posted, w.ana)
    later = bill(
        books,
        [("1", "999")],
        date=TODAY,
        due_date=TODAY + dt.timedelta(days=30),
        supplier_invoice_no="C-9",
    )
    bill_posting.approve(later, w.ana)
    waiting = bill(books, [("1", "3000")], date=TODAY, user=dana, supplier_invoice_no="C-77")
    submit(waiting, dana)
    # A tax payment started by Dana, above her (missing) limit: awaiting approval.
    obl = obligation(org, due_date=TODAY + dt.timedelta(days=10))
    tax = payment(obl, status="awaiting_approval", initiated_by=dana)
    engagement = create_engagement(w.firm, org, user=w.sam, lines=[LineInput(w.year_end)])
    letter = send_for_signature(engagement, user=w.sam)
    request = sent(w, due_date=TODAY + dt.timedelta(days=20))
    subscribe(
        org,
        None,
        status=SubscriptionStatus.TRIALING,
        current_period_end=timezone.now() + dt.timedelta(days=3, hours=1),
    )
    return {
        "org": org,
        "dana": dana,
        "waiting_bill": waiting,
        "tax_payment": tax,
        "letter": letter,
        "engagement": engagement,
        "request": request,
    }
