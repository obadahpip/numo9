"""F-07-T12 — audit of the negative-balance controls, as the audit viewer (``GET audit/events``)
shows them: a policy change reads "Edited" on a "Negative-balance policy" with the old and the
new action; a posting past a WARN reads "Posted below zero, with a reason" whatever its source —
a spend by the owner (chequing warns, the owner holds ``accounting.banking.allow_negative``), a
transfer by the adviser out of Petty Cash — with the reason, the shortfall, the source and what
the policy said.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from numo9.banking.models import BankTransactionKind, CashControlPolicy, TaxMode
from numo9.banking.services import create_bank_account
from numo9.banking.transactions import MoneyLine, MoneySpec, record_bank_transaction
from numo9.banking.transfers import record_transfer
from numo9.ledger.models import Account
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.sales_helpers import DAY, sales_books

pytestmark = pytest.mark.django_db
REASON = "Owner tops the float up on Monday."


@pytest.fixture
def books() -> dict[str, Any]:
    books = sales_books()
    org = books["org"]
    books.update(people(org))
    books["chequing"] = create_bank_account(org, type="chequing", display_name="TD Chequing")
    books["petty"] = create_bank_account(org, type="cash", display_name="Petty Cash")
    with org_context(org):
        books["office"] = Account.objects.filter(subtype="operating_expense").order_by("code")[0]
    return books


def _events(books: dict[str, Any], action: str) -> list[dict[str, Any]]:
    client = APIClient()
    client.force_authenticate(books["owner"])
    response = client.get(
        f"/api/v1/o/{books['org'].public_id}/audit/events",
        {"action": action, "from": "2026-01-01", "to": "2026-12-31"},
    )
    assert response.status_code == 200, response.content
    rows: list[dict[str, Any]] = response.json()["results"]
    return rows


def test_policy_change_is_audited_with_its_labels(books: dict[str, Any]) -> None:
    client = APIClient()
    client.force_authenticate(books["owner"])
    changed = client.put(
        f"/api/v1/o/{books['org'].public_id}/bank-settings/cash-policies",
        {"policies": [{"account_type": "chequing", "standard": "block", "adviser": "warn"}]},
        format="json",
    )
    assert changed.status_code == 200, changed.content
    (event,) = _events(books, "banking.cashcontrolpolicy.updated")
    assert event["action_label"] == "Edited"
    assert event["record"]["type_label"] == "Negative-balance policy"
    (change,) = event["changes"]
    assert (change["label"], change["old"], change["new"]) == ("For everyone else", "warn", "block")
    assert event["actor"]["user"]["name"] == "Dana Lee"


def test_override_of_a_spend_and_a_transfer_is_audited(books: dict[str, Any]) -> None:
    record_bank_transaction(
        MoneySpec(
            kind=BankTransactionKind.SPEND,
            bank_account=books["chequing"],
            date=DAY,
            tax_mode=TaxMode.NO_TAX,
            lines=[MoneyLine(books["office"], Decimal("50.00"))],
        ),
        user=books["owner"],
        override_reason=REASON,
    )
    record_transfer(
        books["petty"],
        books["chequing"],
        date=DAY,
        amount="20.00",
        user=books["adviser"],
        override_reason=REASON,
    )
    spend, transfer = sorted(
        _events(books, "ledger.journalentry.override"), key=lambda e: e["meta"]["source"]
    )
    for event in (spend, transfer):
        assert event["action_label"] == "Posted below zero, with a reason"
        assert event["meta"]["reason"] == REASON
    assert spend["meta"]["source"] == "banking.banktransaction"
    assert spend["actor"]["user"]["name"] == "Dana Lee"  # not an adviser: allowed by permission
    assert spend["meta"]["shortfalls"] == ["TD Chequing would be −50.00 on 15 Jun 2026"]
    assert spend["meta"]["actions"] == [{"account_type": "chequing", "action": "warn"}]
    assert transfer["meta"]["source"] == "banking.banktransfer"
    assert transfer["actor"]["user"]["name"] == "Sam Patel"
    assert transfer["meta"]["actions"] == [{"account_type": "cash", "action": "warn"}]
    with org_context(books["org"]):
        assert CashControlPolicy.objects.count() == 4  # defaults untouched
