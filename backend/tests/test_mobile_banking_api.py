"""Y-02-T09 / Y-02-T11 — the banking API as the mobile app uses it.

- Register (transactions list): ``direction=in|out``, ``reconciled=true|false``, newest first and
  pages (``limit`` / ``offset`` → ``count``, ``next_offset``) — the running balances stay true.
- Spend money with an ``Idempotency-Key``: the same key and body twice (a double tap, a retry)
  post one transaction and answer the first response again; another body with the same key → 422;
  a refused (400) request does not use the key up.
- F-07 from the app: petty cash going to −994.17 is blocked (409 ``ledger.journal.negative_cash``)
  for the owner and warns (422 ``ledger.journal.override_reason_required``) for an adviser, with
  the shortfall the app shows.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.banking.models import (
    BankTransaction,
    BankTransactionKind,
    ReconciliationLedgerItem,
    ReconciliationMatch,
)
from numo9.banking.services import create_bank_account
from numo9.banking.transactions import MoneyLine, MoneySpec, record_bank_transaction
from numo9.ledger.models import Account, JournalLine
from numo9.ledger.template import load_template
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    org = Organisation.objects.create(name="Refined Interiors Inc.")
    load_template(org, "ON")
    who = people(org)
    bank = create_bank_account(org, type="chequing", display_name="TD Chequing")
    cash = create_bank_account(org, type="cash", display_name="Petty Cash")
    with org_context(org):
        office = Account.objects.filter(subtype="operating_expense").order_by("code").first()
        sales = Account.objects.filter(subtype="revenue").order_by("code").first()
    owner, adviser = Client(), Client()
    owner.force_login(who["owner"])
    adviser.force_login(who["adviser"])
    return {
        "org": org,
        "bank": bank,
        "cash": cash,
        "office": office,
        "sales": sales,
        "owner": owner,
        "adviser": adviser,
    }


def _url(b: dict[str, Any], suffix: str) -> str:
    return f"/api/v1/o/{b['org'].public_id}/{suffix}"


def _money(b: dict[str, Any], kind: str, amount: str, day: int) -> Any:
    account = b["office"] if kind == BankTransactionKind.SPEND else b["sales"]
    return record_bank_transaction(
        MoneySpec(kind, b["bank"], dt.date(2026, 6, day), [MoneyLine(account, D(amount))]),
        user=None,
    )


def _register(b: dict[str, Any], query: str) -> dict[str, Any]:
    response = b["owner"].get(_url(b, f"bank-accounts/{b['bank'].public_id}/register?{query}"))
    assert response.status_code == 200, response.content[:400]
    body: dict[str, Any] = response.json()
    return body


def test_register_direction_reconciled_newest_and_pages(books: dict[str, Any]) -> None:
    b = books
    _money(b, BankTransactionKind.RECEIVE, "1000.00", 1)
    _money(b, BankTransactionKind.SPEND, "200.00", 5)
    _money(b, BankTransactionKind.SPEND, "30.00", 9)
    _money(b, BankTransactionKind.RECEIVE, "15.00", 12)

    # Every row says whether it is reconciled; none is yet.
    everything = _register(b, "")
    assert [r["reconciled"] for r in everything["results"]] == [False] * 4
    assert everything["count"] == 4 and everything["next_offset"] is None

    # Newest first, two per page; balances are the true running balances.
    first = _register(b, "order=newest&limit=2")
    assert [(r["date"], r["balance"]) for r in first["results"]] == [
        ("2026-06-12", "785.00"),
        ("2026-06-09", "770.00"),
    ]
    assert (first["count"], first["offset"], first["next_offset"]) == (4, 0, 2)
    second = _register(b, "order=newest&limit=2&offset=2")
    assert [r["balance"] for r in second["results"]] == ["800.00", "1000.00"]
    assert second["next_offset"] is None

    # Money in / money out.
    assert [r["received"] for r in _register(b, "direction=in")["results"]] == [
        "1000.00",
        "15.00",
    ]
    assert [r["spent"] for r in _register(b, "direction=out")["results"]] == ["200.00", "30.00"]

    # Reconcile the 200.00 spend (an active match item) → only the other three are unreconciled.
    with org_context(b["org"]):
        line = JournalLine.objects.get(account=b["bank"].gl_account, credit=D("200.00"))

        match = ReconciliationMatch.objects.create(
            organisation=b["org"],
            bank_account=b["bank"],
            kind="one_to_one",
            total=D("-200.00"),
            date=dt.date(2026, 6, 5),
        )
        ReconciliationLedgerItem.objects.create(
            organisation=b["org"],
            match=match,
            entry=line.entry,
            line_id=line.id,
            line_no=line.line_no,
            amount=D("-200.00"),
        )
    open_rows = _register(b, "reconciled=false")["results"]
    assert [r["spent"] or r["received"] for r in open_rows] == ["1000.00", "30.00", "15.00"]
    assert [r["spent"] for r in _register(b, "reconciled=true")["results"]] == ["200.00"]

    # Before the opening reconciled date counts as reconciled too.
    b["bank"].reconciliation_opening_date = dt.date(2026, 6, 1)
    b["bank"].save(update_fields=["reconciliation_opening_date"])
    assert [r["date"] for r in _register(b, "reconciled=false")["results"]] == [
        "2026-06-09",
        "2026-06-12",
    ]


def _spend_body(b: dict[str, Any], bank: Any, amount: str, **extra: Any) -> dict[str, Any]:
    return {
        "kind": "spend",
        "bank_account": str(bank.public_id),
        "date": "2026-06-15",
        "reference": "Staples",
        "tax_mode": "no_tax",
        "lines": [{"account": str(b["office"].public_id), "amount": amount}],
        **extra,
    }


def _post(client: Client, path: str, body: dict[str, Any], key: str | None) -> Any:
    headers = {"Idempotency-Key": key} if key else {}
    return client.post(path, body, content_type="application/json", headers=headers)


def test_double_tap_with_one_key_posts_one_transaction(books: dict[str, Any]) -> None:
    b = books
    _money(b, BankTransactionKind.RECEIVE, "1000.00", 1)
    path = _url(b, "bank-transactions")
    body = _spend_body(b, b["bank"], "113.00")

    first = _post(b["owner"], path, body, "mob-key-1")
    again = _post(b["owner"], path, body, "mob-key-1")
    assert (first.status_code, again.status_code) == (201, 201)
    assert again.json()["id"] == first.json()["id"]
    assert again["Idempotent-Replayed"] == "true"
    with org_context(b["org"]):
        assert BankTransaction.objects.filter(kind="spend").count() == 1

    # The same key for another request → 422; a new key posts a new one.
    other = _post(b["owner"], path, _spend_body(b, b["bank"], "50.00"), "mob-key-1")
    assert (other.status_code, other.json()["code"]) == (
        422,
        "public_api.idempotency_key_reused",
    )
    assert (
        _post(b["owner"], path, _spend_body(b, b["bank"], "50.00"), "mob-key-2").status_code == 201
    )

    # A request the serializer refuses (400) leaves the key free for the corrected one.
    bad = _post(b["owner"], path, {**body, "kind": "bogus"}, "mob-key-3")
    assert bad.status_code == 400
    fixed = _post(b["owner"], path, _spend_body(b, b["bank"], "20.00"), "mob-key-3")
    assert fixed.status_code == 201
    with org_context(b["org"]):
        assert BankTransaction.objects.filter(kind="spend").count() == 3

    # Without a key nothing changes (the web app).
    assert _post(b["owner"], path, body, None).status_code == 201


def test_petty_cash_negative_blocks_owner_and_warns_adviser(books: dict[str, Any]) -> None:
    b = books
    path = _url(b, "bank-transactions")
    body = _spend_body(b, b["cash"], "994.17")

    blocked = _post(b["owner"], path, body, "mob-cash-1")
    assert blocked.status_code == 409
    payload = blocked.json()
    assert payload["code"] == "ledger.journal.negative_cash"
    assert payload["adviser"] is False
    assert payload["shortfalls"][0]["lowest"] == "-994.17"

    warned = _post(b["adviser"], path, body, "mob-cash-2")
    assert warned.status_code == 422
    assert warned.json()["code"] == "ledger.journal.override_reason_required"
    assert warned.json()["adviser"] is True
    posted = _post(
        b["adviser"], path, {**body, "override_reason": "Owner paid from pocket"}, "mob-cash-3"
    )
    assert posted.status_code == 201, posted.json()
    assert posted.json()["override"]["reason"] == "Owner paid from pocket"
