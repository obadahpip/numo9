"""K-05-T03 — widget data services reuse the report services (integration): on the dashboard
fixture (``org_dashboard_helpers``) every widget's figure equals the total of the report it links
to — bank & cash (each account = its trial balance row, total = the cash flow statement's closing
cash, petty cash included), cash in and out (in − out = the direct cash flow statement's net
change, month by month; transfers between cash accounts are no flow), bills to pay and invoices
owed (= the aged payables / receivables totals, overdue = everything past Current), the P&L
snapshot (= the profit and loss figures for the same dates) and the watchlist (= trial balance).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.dashboard.data import widget_data
from numo9.reports.engine import registry
from tests.org_dashboard_helpers import TODAY, dashboard_books

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    return dashboard_books()


def run(org: Any, report: str, **params: Any) -> Any:
    return registry.get(report).run(org, params)


def by_key(result: Any) -> dict[str, Any]:
    return {row.key: row for row in [*result.rows, *result.totals]}


def tb_balance(org: Any, code: str, day: dt.date = TODAY) -> Decimal:
    row = by_key(run(org, "trial_balance", as_of=day.isoformat()))[f"account:{code}"]
    debit, credit = (v or D("0") for v in row.values)
    return debit - credit


def test_bank_cash_equals_the_reports(books: dict[str, Any]) -> None:
    org = books["org"]
    data = widget_data("bank_cash", org, books["owner"], today=TODAY)
    accounts = {a["name"]: a for a in data["accounts"]}
    assert set(accounts) == {"Operating chequing", "Petty cash"}
    for account in accounts.values():
        assert D(account["balance"]) == tb_balance(org, account["code"])
    assert accounts["Petty cash"]["balance"] == "120.00" and accounts["Petty cash"]["in_cash"]
    closing = by_key(run(org, "cash_flow", date_from="2026-01-01", date_to=TODAY.isoformat()))[
        "cash_closing"
    ].values[0]
    assert D(data["total"]) == closing == D("9420.00")  # 10,000 − 500 paid − 80 petty cash spent
    assert data["cash_definition"] == ["chequing", "savings", "cash"]


def test_cash_in_out_equals_the_direct_cash_flow(books: dict[str, Any]) -> None:
    org = books["org"]
    data = widget_data("cash_in_out", org, books["owner"], {"months": 12}, today=TODAY)
    assert len(data["months"]) == 12 and data["months"][-1]["month"] == "2026-07"
    for month in data["months"]:
        net = by_key(run(org, "cash_flow_direct", date_from=month["start"], date_to=month["end"]))[
            "net_change"
        ].values[0]
        assert D(month["in"]) - D(month["out"]) == (net or D("0")), month
    july = data["months"][-1]
    # the 200.00 transfer to petty cash is no flow: out = 300.00 bill payment + 80.00 supplies
    assert (july["in"], july["out"]) == ("0.00", "380.00")
    january = next(m for m in data["months"] if m["month"] == "2026-01")
    assert january["in"] == "10000.00"


def test_bills_and_invoices_equal_the_aged_reports(books: dict[str, Any]) -> None:
    org = books["org"]
    for key, report in (
        ("bills_to_pay", "aged_payables_summary"),
        ("invoices_owed", "aged_receivables_summary"),
    ):
        data = widget_data(key, org, books["owner"], today=TODAY)
        result = run(org, report, as_of=TODAY.isoformat())
        [total] = result.totals
        assert D(data["total"]) == total.values[-1], key
        assert D(data["overdue"]) == total.values[-1] - total.values[0], key
        assert [b["amount"] for b in data["buckets"]] == [f"{v:.2f}" for v in total.values[:-1]]
    bills = widget_data("bills_to_pay", org, books["owner"], today=TODAY)
    assert bills["total"] == "1570.00"  # B 970 + C 250 + D 400 − credit 50
    assert bills["open_count"] == 3 and bills["overdue_count"] == 2


def test_pnl_snapshot_equals_the_profit_and_loss(books: dict[str, Any]) -> None:
    org = books["org"]
    for period, start in (("mtd", "2026-07-01"), ("ytd", "2026-01-01")):
        data = widget_data("pnl_snapshot", org, books["owner"], {"period": period}, today=TODAY)
        assert data["date_from"] == start
        pnl = by_key(run(org, "profit_and_loss", date_from=start, date_to=TODAY.isoformat()))
        assert D(data["net"]) == pnl["net_income"].values[0], period
        income = sum(
            (pnl[k].values[0] or D("0") for k in ("total:revenue", "total:other_income")), D("0")
        )
        assert D(data["income"]) == income
        assert D(data["income"]) - D(data["expenses"]) == D(data["net"])
    july = widget_data("pnl_snapshot", org, books["owner"], {"period": "mtd"}, today=TODAY)
    assert july["expenses"] == "480.00"  # bill D 400.00 + petty cash supplies 80.00


def test_watchlist_equals_the_trial_balance(books: dict[str, Any]) -> None:
    org = books["org"]
    chosen = [str(books["petty"].gl_account.public_id), str(books["expense"].public_id)]
    data = widget_data("account_watchlist", org, books["owner"], {"accounts": chosen}, today=TODAY)
    assert [a["id"] for a in data["accounts"]] == chosen
    for account in data["accounts"]:
        assert D(account["balance"]) == tb_balance(org, account["code"])
