"""K-07-T15 — the book chosen on a report is remembered per person, per organisation, per report:
``PUT reports/<report>/book`` takes one of the report's books; the catalogue returns it (null
until chosen); another person's choice is their own."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.reports.models import ReportBookChoice
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.report_helpers import report_books

pytestmark = pytest.mark.django_db


def member(org: Any, email: str) -> Client:
    user = User.objects.create_user(email, name=email)
    OrganisationMember.objects.create(organisation=org, user=user, role="owner")
    client = Client()
    client.force_login(user)
    return client


def books_of(client: Client, base: str) -> dict[str, Any]:
    body = client.get(base).json()
    return {r["id"]: r["book"] for group in body["categories"] for r in group["reports"]}


def test_choice_is_remembered_per_person_and_report() -> None:
    books = report_books()
    org = books["org"]
    base = f"/api/v1/o/{org.public_id}/reports"
    alice, bob = member(org, "alice@refined.ca"), member(org, "bob@refined.ca")
    assert books_of(alice, base)["profit_and_loss"] is None
    for book in ("tax", "side_by_side"):
        sent = alice.put(f"{base}/profit-and-loss/book", {"book": book}, "application/json")
        assert sent.status_code == 204
    assert (
        alice.put(f"{base}/general-ledger/book", {"book": "tax"}, "application/json").status_code
        == 204
    )
    mine = books_of(alice, base)
    assert (mine["profit_and_loss"], mine["general_ledger"], mine["trial_balance"]) == (
        "side_by_side",
        "tax",
        None,
    )
    assert books_of(bob, base)["profit_and_loss"] is None
    with org_context(org):
        assert ReportBookChoice.objects.count() == 2


def test_only_the_reports_books_are_accepted() -> None:
    books = report_books()
    base = f"/api/v1/o/{books['org'].public_id}/reports"
    client = member(books["org"], "carol@refined.ca")
    for slug, body in (
        ("general-ledger", {"book": "side_by_side"}),  # no side by side there
        ("profit-and-loss", {"book": "both"}),
        ("profit-and-loss", {}),
        ("aged-receivables-summary", {"book": "tax"}),  # a report without a book
    ):
        refused = client.put(f"{base}/{slug}/book", body, "application/json")
        assert refused.status_code == 400, slug
        assert refused.json()["code"] == "reports.book.unknown"
    assert client.put(f"{base}/nope/book", {"book": "tax"}, "application/json").status_code == 404
