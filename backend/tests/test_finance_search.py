"""FN-01-T15 — loans in the global search (A-09): the contract number finds the loan first
(exact, like an account code), the lender and the type are words, a renamed lender re-indexes
its loans, and without the Finance product the loan is shown locked; people without the loans
permission don't see it."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.finance.models import LoanType
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.entitlement_helpers import package, subscribe
from tests.finance_helpers import car_loan, chart_org, lender

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    org = chart_org()
    car_loan(org, provision=False)
    car_loan(
        org,
        provision=False,
        type=LoanType.SHAREHOLDER,
        contact=lender(org, "Anne Tremblay"),
        reference="SH-001",
        term_months=None,
        payment_type="custom",
        payment_amount="500",
        nominal_annual_rate="0",
    )
    return org


def as_role(org: Organisation, role: str) -> Client:
    person = User.objects.create_user(f"{role}@maple.ca", name=role)
    OrganisationMember.objects.create(organisation=org, user=person, role=role)
    client = Client()
    client.force_login(person)
    return client


def records(client: Client, org: Organisation, q: str) -> list[dict[str, Any]]:
    response = client.get(f"/api/v1/o/{org.public_id}/search", {"q": q})
    assert response.status_code == 200, response.content
    return list(response.json()["records"])


def test_contract_number_finds_the_loan_first(org: Organisation) -> None:
    owner = as_role(org, "owner")
    first = records(owner, org, "VL-2026-0418")[0]
    assert (first["type"], first["title"], first["match"]) == (
        "finance.loan",
        "Vehicle loan — RBC Royal Bank",
        "code",
    )
    assert first["url"].startswith(f"/o/{org.public_id}/finance/loans/")
    assert "VL-2026-0418" in first["subtitle"]
    assert records(owner, org, "vl-2026-0418")[0]["title"] == "Vehicle loan — RBC Royal Bank"


def test_lender_and_type_are_words(org: Organisation) -> None:
    owner = as_role(org, "owner")
    assert "Vehicle loan — RBC Royal Bank" in [r["title"] for r in records(owner, org, "RBC")]
    shareholder = [r["title"] for r in records(owner, org, "shareholder")]
    assert "Shareholder loan — Anne Tremblay" in shareholder


def test_a_renamed_lender_reindexes_its_loans(org: Organisation) -> None:
    owner = as_role(org, "owner")
    with org_context(org):
        from numo9.contacts.models import Contact

        rbc = Contact.objects.get(display_name="RBC Royal Bank")
        rbc.display_name = "Royal Bank of Canada"
        rbc.save()
    titles = [r["title"] for r in records(owner, org, "Royal Bank of Canada")]
    assert "Vehicle loan — Royal Bank of Canada" in titles


def test_locked_without_finance_and_hidden_without_permission(org: Organisation) -> None:
    package("finance", ["accounting", "finance"], "Finance plus")
    subscribe(org, package("starter", ["accounting", "tax"], "Starter"))
    owner = as_role(org, "owner")
    found = [r for r in records(owner, org, "VL-2026-0418") if r["type"] == "finance.loan"]
    assert found and found[0].get("locked")
    clerk = as_role(org, "employee")
    assert [r for r in records(clerk, org, "VL-2026-0418") if r["type"] == "finance.loan"] == []
