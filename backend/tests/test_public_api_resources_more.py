"""W-01-T17 — read resources: journals, bank transactions, tax payments (source-deduction
remittance payments; the G-09 seam), pay-run summaries and stock levels — and the security test:
**sensitive fields are absent** (no SIN, no bank account / transit / institution numbers, no
employee names or per-employee amounts in pay-run summaries)."""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.banking.services import create_bank_account
from numo9.banking.transactions import MoneyLine, MoneySpec, record_bank_transaction
from numo9.ledger.models import Account
from numo9.public_api.resources import payroll as payroll_resource
from numo9.public_api.resources.tax_payments import SOURCES
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.public_api_helpers import ALL_SCOPES, bearer, issue_key
from tests.sales_helpers import draft, sales_books

pytestmark = pytest.mark.django_db

API = "/api/public/v1"
SIN = "046454286"


def _walk(node: Any) -> tuple[set[str], set[str]]:
    keys: set[str] = set()
    values: set[str] = set()
    if isinstance(node, dict):
        for key, value in node.items():
            keys.add(str(key))
            more_keys, more_values = _walk(value)
            keys |= more_keys
            values |= more_values
    elif isinstance(node, list):
        for value in node:
            more_keys, more_values = _walk(value)
            keys |= more_keys
            values |= more_values
    elif node is not None:
        values.add(str(node))
    return keys, values


def get(plain: str, path: str, **params: Any) -> Any:
    return Client().get(f"{API}{path}", params, headers=bearer(plain))


def test_journals_and_bank_transactions_without_bank_numbers() -> None:
    books = sales_books()
    who = people(books["org"])
    _key, plain = issue_key(books["org"], ALL_SCOPES)
    invoice = approve(draft(books, [("1", "100.00", "sales.ON.standard")]), who["owner"])
    bank = create_bank_account(
        books["org"], type="chequing", display_name="TD Chequing", account_last4="4521"
    )
    with org_context(books["org"]):
        bank.transit_number, bank.institution_number = "12345", "004"
        bank.save()
        revenue = Account.objects.filter(subtype="revenue").order_by("code").first()
        assert revenue is not None
        record_bank_transaction(
            MoneySpec("receive", bank, dt.date(2026, 6, 20), [MoneyLine(revenue, Decimal("50.00"))])
        )
    journals = get(plain, "/journals").json()["data"]
    assert journals
    entry = next(j for j in journals if j["source_id"] == str(invoice.pk) or j["lines"])
    debit = sum(Decimal(line["debit"]) for line in entry["lines"])
    credit = sum(Decimal(line["credit"]) for line in entry["lines"])
    assert debit == credit > 0
    assert get(plain, f"/journals/{entry['id']}").json()["id"] == entry["id"]
    assert get(plain, "/journals", date_from="2030-01-01").json()["data"] == []
    transactions = get(plain, "/bank-transactions")
    body = transactions.json()
    assert [(t["kind"], t["total"], t["bank_account_name"]) for t in body["data"]] == [
        ("receive", "50.00", "TD Chequing")
    ]
    # No bank numbers, not even the last four digits: no such key, no such value.
    keys, values = _walk(body)
    assert not {k for k in keys if any(w in k for w in ("transit", "institution", "last4"))}
    assert not {"12345", "004", "4521"} & values


def test_pay_run_summary_has_totals_only() -> None:
    from tests.payroll_run_helpers import chart_org, priced_run

    org = chart_org()
    pay_run = priced_run(org, "2000.00", "100.00")
    with org_context(org):
        worker = pay_run.lines.get().worker
        worker.sin = SIN
        worker.save()
        name = worker.legal_last_name
    _key, plain = issue_key(org, ["payroll:read"])
    listed = get(plain, "/pay-runs")
    assert listed.status_code == 200, listed.content
    (summary,) = listed.json()["data"]
    assert tuple(summary) == payroll_resource.FIELDS  # nothing but the documented totals
    assert (summary["employees"], summary["gross"]) == (1, "2000.00")
    detail = get(plain, f"/pay-runs/{summary['id']}")
    raw = listed.content.decode() + detail.content.decode()
    for secret in (SIN, "046 454 286", '"sin"', "bank", name):
        assert secret not in raw


def test_tax_payments_from_remittances_and_the_g09_seam() -> None:
    assert list(SOURCES) == ["payroll_remittance"]  # G-09 registers "tax_payment" beside it
    org, _ = sales_books()["org"], None
    _key, plain = issue_key(org, ["tax:read"])
    response = get(plain, "/tax-payments")
    assert response.status_code == 200 and response.json()["data"] == []
    unknown = get(plain, "/tax-payments", kind="nope")
    assert unknown.status_code == 400 and "payroll_remittance" in json.dumps(unknown.json())


def test_stock_levels() -> None:
    from numo9.inventory.models import StockLevel
    from tests.inventory_helpers import location, tracked_item

    books = sales_books()
    org = books["org"]
    item = tracked_item(org)
    with org_context(org):
        place = location(org, "WH1", "Warehouse")
        StockLevel.objects.create(
            organisation=org,
            item=item,
            location=place,
            qty_on_hand=Decimal("12"),
            qty_reserved=Decimal("2"),
        )
    _key, plain = issue_key(org, ["inventory:read"])
    body = get(plain, "/stock-levels", item_id=str(item.public_id)).json()
    assert [
        (r["item_code"], r["location_code"], r["qty_on_hand"], r["qty_available"])
        for r in body["data"]
    ] == [(item.code, "WH1", "12.0000", "10.0000")]
    _other, accounting_only = issue_key(org, ["accounting:read"])
    assert get(accounting_only, "/stock-levels").status_code == 403
