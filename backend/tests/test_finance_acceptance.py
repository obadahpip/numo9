"""FN-01-T17 — acceptance of the loan register (Project_Phases.md FN-01: "Loan creates liability
account link; data validated"; the phase plan adds "disbursement never double-posts").

Through the API, as the owner of an organisation with the template chart:

- **liability account link** — saving a loan with its accounts confirmed links it to its own
  liability sub-account (under the Loan parent, GIFI 3140, named after the loan), the interest
  expense and accrued interest accounts; a lent loan gets a receivable instead;
- **data validated** — impossible terms are refused with plain-language messages on their
  fields (rate, balloon, dates, whole payments, frequency / compounding combinations) and nothing
  is saved;
- **single posting** — activating with the disbursement posts one balanced journal, Dr bank /
  Cr loan liability; a second disbursement (or link) is refused naming the journal; a loan whose
  disbursement is already in the books is linked and nothing new is posted; the ledger balance of
  the loan account equals the principal either way.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.finance.balances import outstanding
from numo9.finance.models import Loan
from numo9.ledger.models import Account, JournalEntry, JournalLine
from numo9.ledger.services import post_journal
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.finance_helpers import account, chart_org, lender
from tests.journal_helpers import pay, people

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    client = Client()
    client.force_login(people(org)["owner"])
    return {
        "org": org,
        "client": client,
        "base": f"/api/v1/o/{org.public_id}/finance/loans",
        "rbc": lender(org),
    }


def send(client: Client, method: str, url: str, data: Any = None) -> Any:
    return getattr(client, method)(url, data or {}, content_type="application/json")


def car(ctx: dict[str, Any], **fields: Any) -> Any:
    return send(
        ctx["client"],
        "post",
        ctx["base"],
        {
            "type": "vehicle",
            "contact": str(ctx["rbc"].public_id),
            "reference": "VL-2026-0418",
            "principal": "35000",
            "nominal_annual_rate": "6.99",
            "term_months": 60,
            "payment_frequency": "monthly",
            "disbursement_date": "2026-11-15",
            "first_payment_date": "2026-12-01",
            "bank_account": str(account(ctx["org"], "1010").public_id),
            "provision_accounts": True,
            **fields,
        },
    )


def entries(org: Organisation) -> int:
    with org_context(org):
        return int(JournalEntry.objects.count())


def test_loan_creates_its_liability_account_link(ctx: dict[str, Any]) -> None:
    made = car(ctx)
    assert made.status_code == 201, made.content
    body = made.json()
    with org_context(ctx["org"]):
        liability = Account.objects.get(public_id=body["loan_account"]["id"])
        loan = Loan.objects.get(public_id=body["id"])
        assert (liability.type, liability.gifi_id, liability.name) == (
            "liability",
            "3140",
            "Vehicle loan — RBC Royal Bank",
        )
        assert liability.parent is not None and liability.parent.code == "2700"
        assert loan.loan_account_id == liability.pk
        assert loan.interest_account is not None and loan.interest_account.gifi_id == "8710"
        assert loan.accrued_interest_account is not None
        assert loan.accrued_interest_account.type == "liability"
    lent = car(ctx, direction="lent", type="term", reference="LN-7")
    assert lent.status_code == 201, lent.content
    with org_context(ctx["org"]):
        receivable = Account.objects.get(public_id=lent.json()["loan_account"]["id"])
    assert (receivable.type, receivable.gifi_id) == ("asset", "2360")


@pytest.mark.parametrize(
    ("fields", "field", "words"),
    [
        ({"nominal_annual_rate": "150"}, "nominal_annual_rate", "above 100 %"),
        ({"balloon_amount": "40000"}, "balloon_amount", "must be less than the amount"),
        (
            {"first_payment_date": "2026-11-01"},
            "first_payment_date",
            "before the money was paid out",
        ),
        ({"payment_frequency": "weekly", "term_months": 1}, "term_months", "not a whole number"),
        (
            {"daily_balance_basis": True, "compounding": "monthly"},
            "compounding",
            "compounds daily or not at all",
        ),
        ({"principal": "0"}, "principal", "above zero"),
    ],
)
def test_data_is_validated(
    ctx: dict[str, Any], fields: dict[str, Any], field: str, words: str
) -> None:
    before = Loan._base_manager.count()
    refused = car(ctx, **fields)
    assert refused.status_code == 400, refused.content
    message = refused.json()[field][0]
    assert words in message and "invalid" not in message.lower()
    assert Loan._base_manager.count() == before


def test_disbursement_posts_once(ctx: dict[str, Any]) -> None:
    c, org = ctx["client"], ctx["org"]
    loan = car(ctx).json()
    url = f"{ctx['base']}/{loan['id']}"
    before = entries(org)
    activated = send(c, "post", f"{url}/activate", {"disburse": True})
    assert activated.status_code == 200, activated.content
    assert entries(org) == before + 1
    entry = activated.json()["disbursement"]["entry"]
    with org_context(org):
        lines = list(
            JournalLine.objects.filter(entry__public_id=entry["id"])
            .order_by("line_no")
            .values_list("account__code", "debit", "credit")
        )
    assert lines == [
        ("1010", Decimal("35000.00"), Decimal("0")),
        (loan["loan_account"]["code"], Decimal("0"), Decimal("35000.00")),
    ]
    for again in (
        send(c, "post", f"{url}/disbursement", {"not_duplicate": True}),
        send(c, "post", f"{url}/disbursement", {"entry": entry["id"]}),
    ):
        assert again.status_code == 409 and again.json()["code"] == "finance.loan.already_disbursed"
    assert entries(org) == before + 1
    with org_context(org):
        assert outstanding(Loan.objects.get(public_id=loan["id"])) == Decimal("35000.00")


def test_a_disbursement_already_in_the_books_is_linked_not_posted(ctx: dict[str, Any]) -> None:
    c, org = ctx["client"], ctx["org"]
    loan = car(ctx).json()
    with org_context(org):
        liability = Account.objects.get(public_id=loan["loan_account"]["id"])
        held = post_journal(
            pay(account(org, "1010"), liability, "35000.00", dt.date(2026, 11, 15)),
            organisation=org,
            user=None,
        )
    url = f"{ctx['base']}/{loan['id']}"
    before = entries(org)
    duplicate = send(c, "post", f"{url}/activate", {"disburse": True})
    # The detector sees the same amount on the bank on that day: link it instead (the
    # activation and the disbursement are one step: neither happened).
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "finance.loan.possible_duplicate"
    assert send(c, "get", url).json()["status"] == "draft"
    linked = send(c, "post", f"{url}/disbursement", {"entry": str(held.public_id)})
    assert linked.status_code == 200, linked.content
    assert send(c, "post", f"{url}/activate").status_code == 200
    body = send(c, "get", url).json()
    assert body["disbursement"]["entry"]["id"] == str(held.public_id)
    assert body["disbursement"]["linked"] is True
    assert entries(org) == before
    with org_context(org):
        assert outstanding(Loan.objects.get(public_id=loan["id"])) == Decimal("35000.00")
