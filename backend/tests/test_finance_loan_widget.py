"""FN-03-T17 — the dashboard tile "Loan payments" (K-05 widget ``loan_payments``).

Acceptance: on 28 Jan 2027, with payment 1 posted, the car loan's payment 2 (1 Jan, grace 5 days)
counts as overdue and payment 3 (1 Feb) as due this week — counts, totals and links; nothing due
→ zeros (the tile's 0 state); the widget is in the library, answered by the dashboard API and
gated (402) without the Finance product.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.test import Client

from numo9.dashboard.data import widget_data
from numo9.dashboard.widgets import LIBRARY
from numo9.finance.posting import post_payment
from numo9.finance.widget import loan_payments
from tests.entitlement_helpers import package, subscribe
from tests.finance_helpers import chart_org
from tests.journal_helpers import people
from tests.loan_posting_helpers import active_car_loan

pytestmark = pytest.mark.django_db
D = dt.date


def test_counts_due_this_week_and_overdue() -> None:
    org = chart_org()
    loan = active_car_loan(org)
    post_payment(loan, 1)
    body = loan_payments(org, D(2027, 1, 28))
    assert body["overdue"]["count"] == 1 and body["overdue"]["amount"] == "692.88"
    (late,) = body["overdue"]["items"]
    assert (late["n"], late["date"], late["loan"]["label"]) == (
        2,
        "2027-01-01",
        "Vehicle loan — RBC Royal Bank",
    )
    assert late["href"] == f"/o/{org.public_id}/finance/loans/{loan.public_id}?tab=postings"
    assert body["due_this_week"]["count"] == 1
    assert body["due_this_week"]["items"][0]["n"] == 3
    assert body["due_this_week"]["amount"] == "692.88"
    # within the grace days a missed payment isn't overdue yet
    assert loan_payments(org, D(2027, 1, 6))["overdue"]["count"] == 0
    assert loan_payments(org, D(2027, 1, 6))["due_this_week"]["count"] == 0


def test_zero_state_library_and_api() -> None:
    org = chart_org()
    owner = people(org)["owner"]
    widget = LIBRARY["loan_payments"]
    assert widget.feature == "finance.loans.read" and str(widget.name) == "Loan payments"
    body = widget_data("loan_payments", org, owner, today=D(2027, 1, 28))
    assert body["due_this_week"] == {"count": 0, "amount": "0.00", "items": []}
    assert body["overdue"] == {"count": 0, "amount": "0.00", "items": []}
    client = Client()
    client.force_login(owner)
    answer = client.get(f"/api/v1/o/{org.public_id}/dashboard/widgets/loan_payments")
    assert answer.status_code == 200 and answer.json()["widget"] == "loan_payments"


def test_gated_without_the_finance_product() -> None:
    """Entitlements are cached until the transaction commits: the subscription is in place before
    the first request."""
    org = chart_org()
    owner = people(org)["owner"]
    package("finance", ["accounting", "finance"], "Finance plus")
    subscribe(org, package("starter", ["accounting", "tax"], "Starter"))
    client = Client()
    client.force_login(owner)
    gated = client.get(f"/api/v1/o/{org.public_id}/dashboard/widgets/loan_payments")
    assert gated.status_code == 402 and gated.json()["code"] == "dashboard.widget.gated"
