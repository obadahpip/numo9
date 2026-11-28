"""F-06-T09 — functional test, through the real API and services: fund petty cash 1,000.00 from
chequing → both balances are correct.

A new organisation (``POST /api/v1/organisations``, the Canadian chart) adds TD Chequing and Petty
Cash, deposits 5,000.00 into chequing, then — as the transfer dialog does — reads the "Fund
petty cash" preset (chequing → cash), checks the transfer (``bank-transfers/check``: ok, nothing
written) and saves it. Then:

- the accounts' ledger balances are 4,000.00 and 1,000.00 (``bank-accounts``), each register's
  last running balance agrees, and the Balance Sheet shows both among the current assets with
  total assets unchanged at 5,000.00;
- the transfer is **one** journal with two lines that nets to zero, and shows on **both**
  accounts' transfer lists (``bank-transfers?bank_account=``);
- petty cash can now pay 1,000.00 but not a cent more (F-07: blocked for the owner);
- the audit log reads "Transfer recorded" — "1,000.00 from TD Chequing to Petty Cash on
  2026-06-15";
- voiding it puts both balances back (5,000.00 / 0.00).

The browser half is frontend/e2e/banking-transfer.spec.ts and banking-transfer-lists.spec.ts
(Vitest: src/banking/TransferDialog.test.tsx, TransfersList.test.tsx).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from numo9.accounts.models import User
from numo9.ledger.models import Account, JournalEntry
from numo9.ledger.template import load_template
from numo9.orgsettings.service import get_settings
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db
DAY = "2026-06-15"


def _balances(client: APIClient, base: str) -> dict[str, str]:
    listed = client.get(f"{base}bank-accounts?status=active").json()["results"]
    return {a["display_name"]: a["ledger_balance"] for a in listed}


def _rows(sheet: dict[str, Any]) -> dict[str, str]:
    return {
        row["label"]: (row["values"] or [""])[0]
        for row in [*sheet["rows"], *sheet.get("totals", [])]
    }


def _spend(client: APIClient, base: str, bank: str, expense: Account, amount: str) -> Any:
    return client.post(
        f"{base}bank-transactions",
        {
            "kind": "spend",
            "bank_account": bank,
            "date": DAY,
            "tax_mode": "no_tax",
            "lines": [{"account": str(expense.public_id), "amount": amount}],
        },
        format="json",
    )


def test_fund_petty_cash_1000_both_balances_correct() -> None:
    owner = User.objects.create_user("dana@refined.ca", name="Dana Lee")
    client = APIClient()
    client.force_authenticate(owner)
    created = client.post(
        "/api/v1/organisations", {"name": "Refined Interiors Inc."}, format="json"
    )
    assert created.status_code == 201, created.content
    org = Organisation.objects.get(public_id=created.json()["id"])
    with org_context(org):
        settings = get_settings(org)
        settings.physical_province = "ON"
        settings.save()
    load_template(org, "ON", actor=owner)
    base = f"/api/v1/o/{org.public_id}/"

    banks = {}
    for kind, name in (("chequing", "TD Chequing"), ("cash", "Petty Cash")):
        made = client.post(
            f"{base}bank-accounts", {"type": kind, "display_name": name}, format="json"
        )
        assert made.status_code == 201, made.content
        banks[kind] = made.json()
    chequing, petty = banks["chequing"]["id"], banks["cash"]["id"]
    with org_context(org):
        equity = Account.objects.filter(subtype="share_capital").order_by("code").first()
        expense = Account.objects.filter(subtype="operating_expense").order_by("code").first()
    assert equity is not None and expense is not None
    deposit = client.post(
        f"{base}bank-transactions",
        {
            "kind": "receive",
            "bank_account": chequing,
            "date": "2026-06-01",
            "tax_mode": "no_tax",
            "lines": [{"account": str(equity.public_id), "amount": "5000.00"}],
        },
        format="json",
    )
    assert deposit.status_code == 201, deposit.content

    # The dialog: the preset fills the accounts, the check says it is fine, then save.
    presets = {p["key"]: p for p in client.get(f"{base}bank-transfers/presets").json()["results"]}
    fund = presets["fund_petty_cash"]
    assert (fund["from_account"]["id"], fund["to_account"]["id"]) == (chequing, petty)
    body = {"from_account": chequing, "to_account": petty, "date": DAY, "amount": "1000.00"}
    checked = client.post(f"{base}bank-transfers/check", body, format="json").json()
    assert (checked["ok"], checked["errors"], checked["shortfalls"]) == (True, [], [])
    with org_context(org):
        assert JournalEntry.objects.filter(type="transfer").count() == 0  # nothing written
    saved = client.post(f"{base}bank-transfers", {**body, "reference": "Float"}, format="json")
    assert saved.status_code == 201, saved.content
    transfer = saved.json()

    # Both balances are correct — on the cards, the registers and the Balance Sheet.
    assert _balances(client, base) == {"TD Chequing": "4000.00", "Petty Cash": "1000.00"}
    for bank, expected in ((chequing, "4000.00"), (petty, "1000.00")):
        register = client.get(f"{base}bank-accounts/{bank}/register").json()["results"]
        assert register[-1]["balance"] == expected
    sheet = _rows(client.get(f"{base}reports/balance-sheet/run", {"as_of": DAY}).json())
    for kind, expected in (("chequing", "4000.00"), ("cash", "1000.00")):
        label = f"{banks[kind]['ledger_account']['code']} · {banks[kind]['display_name']}"
        assert Decimal(sheet[label]) == Decimal(expected), sheet
    assert Decimal(sheet["Total assets"]) == Decimal("5000.00"), sheet

    # One journal, two lines, net zero; on both accounts' lists.
    with org_context(org):
        entry = JournalEntry.objects.get(public_id=transfer["journal"]["id"])
        lines = list(entry.lines.values_list("debit", "credit"))
    assert len(lines) == 2
    assert sum(d - c for d, c in lines) == Decimal("0.00")
    for bank in (chequing, petty):
        listed = client.get(f"{base}bank-transfers", {"bank_account": bank}).json()["results"]
        assert [t["id"] for t in listed] == [transfer["id"]]

    # Petty cash can now pay 1,000.00, not a cent more (F-07 blocks the owner).
    assert _spend(client, base, petty, expense, "1000.01").status_code == 409
    paid = _spend(client, base, petty, expense, "1000.00")
    assert paid.status_code == 201, paid.content
    client.post(f"{base}bank-transactions/{paid.json()['id']}/void", {}, format="json")

    # The audit log names it.
    events = client.get(
        f"{base}audit/events",
        {"action": "banking.banktransfer.created", "from": "2026-01-01", "to": "2026-12-31"},
    ).json()["results"]
    assert [(e["action_label"], e["record"]["label"]) for e in events] == [
        ("Transfer recorded", "1,000.00 from TD Chequing to Petty Cash on 2026-06-15")
    ]

    # Voiding it puts both balances back.
    voided = client.post(f"{base}bank-transfers/{transfer['id']}/void", {}, format="json")
    assert (voided.status_code, voided.json()["status"]) == (200, "voided")
    assert _balances(client, base) == {"TD Chequing": "5000.00", "Petty Cash": "0.00"}
