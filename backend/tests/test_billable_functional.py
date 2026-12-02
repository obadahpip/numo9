"""J-03-T10 — functional test of time & expense to invoice, through the API only, as the people
do it: Alex records time on RENO-24 and submits the week; Dana (owner) approves it; Dana opens a
draft invoice for the project's customer, lists the billable items and adds them (per task);
approves the invoice; revises it (D-03b) removing the cabinets line; the next pull offers the
released cabinets time again and never the demolition time still billed — billed entries are
excluded from the next pull (the deliverable's acceptance)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from tests.billable_helpers import MONDAY, billing_books

pytestmark = pytest.mark.django_db
D = Decimal


def browser(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


def send(client: Client, method: str, url: str, body: Any = None, **headers: str) -> Any:
    if method == "get":
        return client.get(url, body or {})
    return getattr(client, method)(
        url, body or {}, content_type="application/json", headers=headers or None
    )


def test_time_approve_invoice_revise_next_pull_excludes_billed() -> None:
    books = billing_books()
    org = books["org"].public_id
    api = f"/api/v1/o/{org}"
    alex, dana = browser(books["alex"]), browser(books["owner"])

    # 1. Alex records his time (two tasks) and submits the week.
    for task, duration in (("demolition", "7:30"), ("cabinets", "2:00")):
        made = send(
            alex,
            "post",
            f"{api}/time-entries",
            {
                "project": str(books["reno"].public_id),
                "task": str(books[task].public_id),
                "date": MONDAY.isoformat(),
                "duration": duration,
                "billable": True,
            },
        )
        assert made.status_code == 201, made.json()
    week = {"date_from": MONDAY.isoformat(), "date_to": "2026-11-29"}
    submitted = send(alex, "post", f"{api}/time-entries/submit", week)
    assert submitted.status_code == 200, submitted.json()
    assert submitted.json()["submitted"] == 2

    # 2. Dana approves it (approver ≠ submitter).
    waiting = send(dana, "get", f"{api}/time-entries", {"status": "submitted"}).json()
    ids = [row["id"] for row in waiting["results"]]
    approved = send(dana, "post", f"{api}/time-entries/approve", {"ids": ids})
    assert approved.status_code == 200 and approved.json()["approved"] == 2

    # 3. A draft invoice for the project's customer; the picker lists the approved time.
    customer = books["customers"]["ON"]
    draft = send(
        dana,
        "post",
        f"{api}/invoices",
        {"customer": str(customer.public_id), "date": "2026-11-30", "lines": []},
    )
    assert draft.status_code == 201, draft.json()
    invoice = draft.json()["id"]
    picker = f"{api}/invoices/{invoice}/billable-items"
    listed = send(dana, "get", picker).json()
    keys = [item["key"] for item in listed["items"]]
    assert len(keys) == 2
    # 7:30 at 100.00 (project rate) + 2:00 at 120.00 (task rate)
    assert listed["totals"] == {"count": 2, "minutes": 570, "amount": "990.00"}
    dry = send(dana, "post", picker, {"items": keys, "grouping": "task", "dry_run": True})
    added = send(dana, "post", picker, {"items": keys, "grouping": "task"})
    assert added.status_code == 201, added.json()
    lines = added.json()["invoice"]["lines"]
    assert sum((D(line["net"]) for line in lines), D("0")) == D(dry.json()["total"]) == D("990")
    statuses = send(dana, "get", f"{api}/time-entries", {"status": "billed"}).json()
    assert statuses["count"] == 2  # both billed now
    assert send(dana, "get", picker).json()["items"] == []

    # 4. Approve the invoice (revision 0 carries the entries).
    posted = send(dana, "post", f"{api}/invoices/{invoice}/approve", {})
    assert posted.status_code == 200, posted.json()
    detail = send(dana, "get", f"{api}/invoices/{invoice}")
    tag = detail.headers["ETag"]
    current = detail.json()["lines"]
    demolition = next(line for line in current if "Demolition" in line["description"])

    # 5. Revise it: keep the demolition line (its key sent back), remove the cabinets line.
    kept = [
        {
            "description": demolition["description"],
            "quantity": demolition["quantity"],
            "unit_price": demolition["unit_price"],
            "account": demolition["account"]["id"],
            "tax_code": demolition["tax_code"]["id"] if demolition["tax_code"] else None,
            "project": demolition["project"]["id"],
            "billable_key": demolition["billable_key"],
        }
    ]
    revised = send(
        dana,
        "post",
        f"{api}/invoices/{invoice}/revisions",
        {"reason": "Cabinets billed next month", "lines": kept},
        **{"If-Match": tag},
    )
    assert revised.status_code == 201, revised.json()
    assert revised.json()["invoice"]["number_display"].endswith("-1")

    # 6. The next pull: the released cabinets time is offered again, the billed demolition never.
    second = send(
        dana,
        "post",
        f"{api}/invoices",
        {"customer": str(customer.public_id), "date": "2026-12-01", "lines": []},
    ).json()["id"]
    offered = send(dana, "get", f"{api}/invoices/{second}/billable-items").json()["items"]
    assert [(item["task"]["name"], item["minutes"]) for item in offered] == [("Cabinets", 120)]
    billed = send(dana, "get", f"{api}/time-entries", {"status": "billed"}).json()["results"]
    assert [row["task"]["name"] for row in billed] == ["Demolition"]
    assert billed[0]["billed_on"]["number"] == revised.json()["invoice"]["number_display"]
    again = send(dana, "post", f"{api}/invoices/{second}/billable-items", {"items": keys})
    assert again.status_code == 409  # the demolition time is still billed
    assert again.json()["params"]["items"] == [k for k in keys if k != offered[0]["key"]]
