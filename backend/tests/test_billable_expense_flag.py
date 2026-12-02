"""J-03-T03 — the billable-expense flag on bill lines and expense claim lines, with the customer
and the project: stored through the bills and expense claims APIs (and read back), the project's
customer used when none is given, a billable line without a project or a customer refused per
line (API) and at the database (check constraint)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.test import Client

from numo9.ledger.models import Account
from numo9.purchases.models import BillLine, ExpenseClaimLine
from numo9.rbac.models import ApprovalLimit
from numo9.tenancy.context import org_context
from tests.expense_helpers import add_line, make_claim
from tests.project_helpers import customer, project
from tests.purchase_helpers import DAY, purchase_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    books = purchase_books()
    org = books["org"]
    books["birchwood"] = customer(org, "Birchwood Homes")
    books["lakeside"] = customer(org, "Lakeside Retail")
    books["reno"] = project(org, "RENO-24", contact=books["birchwood"])
    books["internal"] = project(org, "INT", "Internal")
    with org_context(org):
        ApprovalLimit.objects.create(
            user=books["owner"], doc_type="bill", max_amount=Decimal("1e5")
        )
        books["travel"] = Account.objects.get(code="6200")
    client = Client()
    client.force_login(books["owner"])
    books["client"] = client
    return books


def send(books: dict[str, Any], method: str, url: str, body: Any) -> Any:
    return getattr(books["client"], method)(url, body, content_type="application/json")


def bill_payload(books: dict[str, Any], **line: Any) -> dict[str, Any]:
    return {
        "supplier": str(books["supplier"].public_id),
        "date": DAY.isoformat(),
        "lines": [
            {
                "description": "Lumber",
                "quantity": "1",
                "unit_price": "172.00",
                "account": str(books["expense"].public_id),
                **line,
            }
        ],
    }


def test_a_bill_line_stores_the_flag_customer_and_project(books: dict[str, Any]) -> None:
    url = f"/api/v1/o/{books['org'].public_id}/bills"
    made = send(
        books,
        "post",
        url,
        bill_payload(
            books,
            project=str(books["reno"].public_id),
            billable=True,
            billable_customer=str(books["lakeside"].public_id),
        ),
    )
    assert made.status_code == 201, made.json()
    line = made.json()["lines"][0]
    assert line["billable"] is True
    assert line["billable_customer"] == {
        "id": str(books["lakeside"].public_id),
        "name": "Lakeside Retail",
    }
    assert line["project"]["code"] == "RENO-24"
    with org_context(books["org"]):
        stored = BillLine.objects.get()
        assert (stored.billable, stored.billable_customer, stored.project) == (
            True,
            books["lakeside"],
            books["reno"],
        )
    # Unflagged: the customer is dropped.
    edited = send(
        books,
        "patch",
        f"{url}/{made.json()['id']}",
        {**bill_payload(books, project=str(books["reno"].public_id)), "version": 1},
    )
    assert edited.status_code == 200, edited.json()
    assert edited.json()["lines"][0]["billable"] is False
    assert edited.json()["lines"][0]["billable_customer"] is None


def test_the_projects_customer_is_used_when_none_is_given(books: dict[str, Any]) -> None:
    made = send(
        books,
        "post",
        f"/api/v1/o/{books['org'].public_id}/bills",
        bill_payload(books, project=str(books["reno"].public_id), billable=True),
    )
    assert made.status_code == 201, made.json()
    assert made.json()["lines"][0]["billable_customer"]["name"] == "Birchwood Homes"


def test_a_billable_line_needs_a_project_and_a_customer(books: dict[str, Any]) -> None:
    url = f"/api/v1/o/{books['org'].public_id}/bills"
    no_project = send(books, "post", url, bill_payload(books, billable=True))
    assert no_project.status_code == 400
    assert "project" in no_project.json()["lines"]["0"]
    no_customer = send(
        books,
        "post",
        url,
        bill_payload(books, billable=True, project=str(books["internal"].public_id)),
    )
    assert no_customer.status_code == 400
    assert "billable_customer" in no_customer.json()["lines"]["0"]


def test_an_expense_claim_line_stores_the_flag(books: dict[str, Any]) -> None:
    made = send(
        books,
        "post",
        f"/api/v1/o/{books['org'].public_id}/expense-claims",
        {
            "title": "Site visit",
            "lines": [
                {
                    "date": DAY.isoformat(),
                    "merchant": "Home Depot",
                    "account": str(books["travel"].public_id),
                    "amount": "113.00",
                    "project": str(books["reno"].public_id),
                    "billable": True,
                }
            ],
        },
    )
    assert made.status_code == 201, made.json()
    line = made.json()["lines"][0]
    assert line["billable"] is True and line["billable_customer"]["name"] == "Birchwood Homes"
    assert line["project"]["code"] == "RENO-24"
    with org_context(books["org"]):
        stored = ExpenseClaimLine.objects.get()
        assert (stored.billable, stored.billable_customer_id, stored.project_id) == (
            True,
            books["birchwood"].pk,
            books["reno"].pk,
        )


def test_the_database_refuses_a_billable_line_without_customer_or_project(
    books: dict[str, Any],
) -> None:
    claim = make_claim(books["org"], books["owner"])
    with (
        pytest.raises(IntegrityError, match="purchases_expenseline_billable_customer_project"),
        transaction.atomic(),
    ):
        add_line(claim, merchant="Home Depot", amount=Decimal("10"), billable=True)
    from tests.bill_helpers import bill

    draft = bill(books, [("1", "10.00")])
    with org_context(books["org"]):
        line = draft.lines.get()
        line.billable = True
        line.project = books["reno"]
        with (
            pytest.raises(IntegrityError, match="purchases_billline_billable_customer_project"),
            transaction.atomic(),
        ):
            line.save()
