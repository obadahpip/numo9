"""J-03-T08 (server side) — the billed badge: a billed time entry in the time-entries list names
the invoice it is on (billed_on: id, number, link); approved time has none."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.timesheets.billing import pull
from tests.billable_helpers import approved_time, billing_books, draft_invoice

pytestmark = pytest.mark.django_db


def test_a_billed_entry_names_its_invoice() -> None:
    books: dict[str, Any] = billing_books()
    billed = approved_time(books["alex"], books["reno"], 60)
    approved = approved_time(books["jo"], books["reno"], 30)
    invoice = draft_invoice(books)
    pull(invoice, [f"time:{billed.public_id}"])
    client = Client()
    client.force_login(books["owner"])
    org = books["org"].public_id
    rows = client.get(f"/api/v1/o/{org}/time-entries", {"status": "billed,approved"}).json()
    by_id = {row["id"]: row for row in rows["results"]}
    assert by_id[str(billed.public_id)]["status"] == "billed"
    assert by_id[str(billed.public_id)]["billed_on"] == {
        "id": str(invoice.public_id),
        "number": "Draft invoice",
        "url": f"/o/{org}/sales/invoices/{invoice.public_id}",
    }
    assert by_id[str(approved.public_id)]["billed_on"] is None
