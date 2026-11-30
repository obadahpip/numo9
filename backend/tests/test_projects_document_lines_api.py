"""J-01-T08 (backend half) — the invoice and bill APIs take and return a project per line (the
shared grid's Project column); an unknown project is refused on its line."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.ledger.models import Account
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill_books
from tests.journal_helpers import people
from tests.project_helpers import project
from tests.sales_helpers import DAY, sales_books

pytestmark = pytest.mark.django_db
NOBODY = "00000000-0000-0000-0000-000000000000"


def test_invoice_lines_carry_their_project() -> None:
    books = sales_books()
    org = books["org"]
    client = Client()
    client.force_login(people(org)["owner"])
    reno = project(org)
    base = f"/api/v1/o/{org.public_id}/invoices"
    line = {
        "description": "Cabinet install",
        "quantity": "1",
        "unit_price": "900",
        "account": str(books["revenue"].public_id),
    }
    body: dict[str, Any] = {
        "customer": str(books["customers"]["ON"].public_id),
        "date": DAY.isoformat(),
        "lines": [{**line, "project": str(reno.public_id)}, line],
    }
    made = client.post(base, body, content_type="application/json")
    assert made.status_code == 201, made.content
    lines = made.json()["lines"]
    assert lines[0]["project"] == {"id": str(reno.public_id), "code": "RENO-24", "name": reno.name}
    assert lines[1]["project"] is None
    body["lines"][0]["project"] = NOBODY
    refused = client.post(base, body, content_type="application/json")
    assert refused.status_code == 400 and "project" in refused.json()["lines"]["0"]


def test_bill_lines_carry_their_project() -> None:
    books = bill_books()
    org = books["org"]
    client = Client()
    client.force_login(books["owner"])
    reno = project(org)
    with org_context(org):
        expense = Account.objects.filter(type="expense").order_by("code").first()
    assert expense is not None
    body: dict[str, Any] = {
        "supplier": str(books["supplier"].public_id),
        "date": DAY.isoformat(),
        "supplier_invoice_no": "NT-311",
        "lines": [
            {
                "description": "Lumber",
                "quantity": "40",
                "unit_price": "8.75",
                "account": str(expense.public_id),
                "project": str(reno.public_id),
            }
        ],
    }
    base = f"/api/v1/o/{org.public_id}/bills"
    made = client.post(base, body, content_type="application/json")
    assert made.status_code == 201, made.content
    assert made.json()["lines"][0]["project"]["code"] == "RENO-24"
    body["lines"][0]["project"] = NOBODY
    body["supplier_invoice_no"] = "NT-312"
    refused = client.post(base, body, content_type="application/json")
    assert refused.status_code == 400 and "project" in refused.json()["lines"]["0"]
