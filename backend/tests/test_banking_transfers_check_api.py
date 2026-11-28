"""F-06-T07 (backend half) — ``POST bank-transfers/check``: what the transfer dialog shows before
saving, nothing written.

Acceptance: a transfer out of an empty petty-cash float names "Petty Cash Float would be −20.00
on 15 Jun 2026" (block for the owner, warn for the adviser) with its remedies — before saving;
funding petty cash from a funded chequing account is ok; a missing side, the same account, an
amount ≤ 0 and a locked period come back as ``errors`` with their codes; nothing is ever
written; an employee gets 403.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.banking.models import BankTransfer
from numo9.ledger.models import JournalEntry
from numo9.orgsettings.models import LockDate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.journal_helpers import people
from tests.test_banking_transfers_api import _accounts, send, url

pytestmark = pytest.mark.django_db
DAY = "2026-06-15"


@pytest.fixture
def books() -> dict[str, Any]:
    from numo9.ledger.template import load_template

    org = Organisation.objects.create(name="Refined Interiors Inc.")
    load_template(org, "ON")
    who = people(org)
    owner, adviser = Client(), Client()
    owner.force_login(who["owner"])
    adviser.force_login(who["adviser"])
    return {"org": org, "owner": owner, "adviser": adviser, **_accounts(org, owner)}


def _check(books: dict[str, Any], client: str = "owner", **body: Any) -> dict[str, Any]:
    payload = {"date": DAY, **body}
    answer = send(books[client], url(books["org"], "bank-transfers/check"), payload)
    assert answer.status_code == 200, answer.content
    found: dict[str, Any] = answer.json()
    return found


def _written(books: dict[str, Any]) -> tuple[int, int]:
    with org_context(books["org"]):
        return BankTransfer.objects.count(), JournalEntry.objects.count()


def test_shortfall_before_saving_with_remedies(books: dict[str, Any]) -> None:
    before = _written(books)
    out_of_petty = {"from_account": books["petty"], "to_account": books["chequing"]}
    blocked = _check(books, **out_of_petty, amount="20.00")
    assert (blocked["ok"], blocked["errors"], blocked["adviser"]) == (False, [], False)
    (shortfall,) = blocked["shortfalls"]
    assert shortfall["message"] == "Petty Cash Float would be −20.00 on 15 Jun 2026"
    assert (shortfall["action"], shortfall["account_type"]) == ("block", "cash")
    kinds = [(r["kind"], r["amount"]) for r in shortfall["remedies"]]
    assert kinds == [("transfer", "20.00"), ("shareholder_loan", "20.00")]
    assert shortfall["remedies"][0]["from_account"]["id"] == books["chequing"]

    warned = _check(books, "adviser", **out_of_petty, amount="20.00")
    assert (warned["adviser"], warned["may_override"]) == (True, True)
    assert warned["shortfalls"][0]["action"] == "warn"

    funded = _check(
        books, from_account=books["chequing"], to_account=books["petty"], amount="1000.00"
    )
    assert funded == {
        "ok": True,
        "errors": [],
        "shortfalls": [],
        "adviser": False,
        "may_override": True,
    }
    assert _written(books) == before


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"from_account": None, "amount": "10.00"}, "banking.transfer.account_required"),
        ({"to_account": "chequing", "amount": "10.00"}, "banking.transfer.same_account"),
        ({"amount": "0"}, "banking.transfer.amount_positive"),
        ({"amount": None}, "banking.transfer.amount_positive"),
    ],
)
def test_rules_come_back_as_errors(books: dict[str, Any], body: dict[str, Any], code: str) -> None:
    payload = {"from_account": books["chequing"], "to_account": books["petty"], **body}
    if payload["to_account"] == "chequing":
        payload["to_account"] = books["chequing"]
    answer = _check(books, **payload)
    assert answer["ok"] is False
    assert [e["code"] for e in answer["errors"]] == [code]
    assert answer["errors"][0]["message"]


def test_locked_period(books: dict[str, Any]) -> None:
    import datetime as dt

    with org_context(books["org"]):
        LockDate(
            organisation=books["org"], module="gl", level="everyone", date=dt.date(2026, 6, 30)
        ).save()
    answer = _check(
        books, from_account=books["chequing"], to_account=books["petty"], amount="100.00"
    )
    assert [e["code"] for e in answer["errors"]] == ["lock.violation"]


def test_employee_is_refused(books: dict[str, Any]) -> None:
    employee = User.objects.create_user("emp@refined.ca", name="Emp")
    OrganisationMember.objects.create(organisation=books["org"], user=employee, role="employee")
    client = Client()
    client.force_login(employee)
    answer = send(
        client,
        url(books["org"], "bank-transfers/check"),
        {"date": DAY, "from_account": books["chequing"], "to_account": books["petty"]},
    )
    assert answer.status_code == 403
