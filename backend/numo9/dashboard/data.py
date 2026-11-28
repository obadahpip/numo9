"""Widget data services (K-05-T03): each dashboard figure comes from the **report service** that
produces it — never separate math (K-05 business rule) — so a widget always equals its report:

- ``bank_cash`` — every bank, card and cash account (petty cash included, F-01) with its ledger
  balance (``banking.balances.ledger_balance``: the accounting-book trial balance figure) and its
  statement balance when one was entered; ``total`` is **cash** under the organisation's cash
  definition (K-02-T09 ``cash_definition``) — the cash flow statement's closing cash
  (``reports.cashflow.cash_balances``); a negative balance is flagged and links to the exceptions
  (NEG_CASH, K-09);
- ``cash_in_out`` — per calendar month (3, 6 or 12, ending this month): money in (debits) and out
  (credits) of the cash accounts, leaving out transfers between two cash accounts; ``in − out``
  is the month's net change in cash of the cash flow statement;
- ``invoices_owed`` / ``bills_to_pay`` — the aged receivables / payables as at today (K-03:
  open items, the organisation's aging settings): ``total`` = the aged report's total, ``overdue``
  = everything past the Current bucket, the buckets for the aging bar, open and overdue counts;
- ``pnl_snapshot`` — month or financial year to date: income, expenses and net income from the
  profit and loss figures (``reports.statements.pnl_figures``, ``net_income``);
- ``account_watchlist`` — the chosen accounts' balances as at today (``aggregation.balances_at``,
  the balance sheet's figures), debit positive.

``widget_data(key, organisation, user, settings, today)`` answers one widget (the per-widget
endpoint, K-05-T06); every answer has ``as_of`` and ``href`` (the report it came from). The
deadlines (K-05-T04), exceptions and approvals widgets (K-05-T05) are in their own modules.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from decimal import Decimal
from typing import Any

from numo9.tenancy.context import org_context

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
BANK_TYPES_ORDER = ("chequing", "savings", "cash", "credit_card", "line_of_credit", "loan")


def money(value: Any) -> str:
    return f"{Decimal(value or 0).quantize(CENT):.2f}"


def _month_start(day: dt.date, back: int = 0) -> dt.date:
    index = day.year * 12 + day.month - 1 - back
    return dt.date(index // 12, index % 12 + 1, 1)


def _month_end(start: dt.date) -> dt.date:
    return _month_start(start, -1) - dt.timedelta(days=1)


# ---- bank & cash -----------------------------------------------------------------------------


def bank_cash(organisation: Any, today: dt.date) -> dict[str, Any]:
    from numo9.banking.balances import ledger_balance
    from numo9.banking.models import BankAccount
    from numo9.reports.cashflow import cash_account_ids, cash_balances, cash_types

    org = organisation.public_id
    banks = list(
        BankAccount.objects.filter(deleted_at__isnull=True, archived_at__isnull=True)
        .select_related("gl_account")
        .order_by("gl_account__code", "pk")
    )
    cash = cash_account_ids(organisation)
    accounts = []
    for bank in banks:
        balance = ledger_balance(bank, today)
        negative = balance < ZERO and bank.type in ("chequing", "savings", "cash")
        accounts.append(
            {
                "id": str(bank.public_id),
                "name": bank.display_name,
                "code": bank.gl_account.code,
                "type": bank.type,
                "currency": bank.currency,
                "balance": money(balance),
                "statement_balance": (
                    None if bank.statement_balance is None else money(bank.statement_balance)
                ),
                "statement_date": (
                    bank.statement_balance_date.isoformat() if bank.statement_balance_date else None
                ),
                "in_cash": bank.gl_account_id in cash,
                "negative": negative,
                "href": f"/o/{org}/banking/{bank.public_id}",
                "exception_href": (
                    f"/o/{org}/accounting/assurance?rule=NEG_CASH&account={bank.gl_account.code}"
                    if negative
                    else None
                ),
            }
        )
    [total] = cash_balances(organisation, [today], "accounting")
    return {
        "accounts": accounts,
        "total": money(total),
        "cash_definition": list(cash_types(organisation)),
        "negative": sum(1 for a in accounts if a["negative"]),
        "href": f"/o/{org}/reports/cash-flow?preset=this_financial_year",
    }


# ---- cash in / out ---------------------------------------------------------------------------


def cash_in_out(organisation: Any, today: dt.date, months: int = 6) -> dict[str, Any]:
    from django.db.models import Q, Sum
    from django.db.models.functions import TruncMonth

    from numo9.reports.aggregation import _lines
    from numo9.reports.cashflow import cash_account_ids

    cash = cash_account_ids(organisation)
    first = _month_start(today, months - 1)
    last = _month_end(_month_start(today))
    figures: dict[dt.date, tuple[Decimal, Decimal]] = {}
    if cash:
        lines = _lines("accounting", None, None).filter(date__gte=first, date__lte=last)
        # entries with a non-cash side: a transfer between two cash accounts is no flow
        flows = lines.filter(~Q(account_id__in=cash)).values("entry_id")
        rows = (
            lines.filter(account_id__in=cash, entry_id__in=flows)
            .annotate(month=TruncMonth("date"))
            .values("month")
            .annotate(debit=Sum("debit"), credit=Sum("credit"))
            .order_by("month")
        )
        for row in rows:
            month = row["month"]
            day = month.date() if isinstance(month, dt.datetime) else month
            figures[day] = (Decimal(row["debit"] or 0), Decimal(row["credit"] or 0))
    out = []
    for back in range(months - 1, -1, -1):
        start = _month_start(today, back)
        money_in, money_out = figures.get(start, (ZERO, ZERO))
        out.append(
            {
                "month": start.isoformat()[:7],
                "start": start.isoformat(),
                "end": _month_end(start).isoformat(),
                "in": money(money_in),
                "out": money(money_out),
                "net": money(money_in - money_out),
            }
        )
    org = organisation.public_id
    return {
        "months": out,
        "total_in": money(sum((Decimal(m["in"]) for m in out), ZERO)),
        "total_out": money(sum((Decimal(m["out"]) for m in out), ZERO)),
        "href": (
            f"/o/{org}/reports/cash-flow-direct?preset=custom"
            f"&date_from={first.isoformat()}&date_to={last.isoformat()}"
        ),
    }


# ---- invoices owed / bills to pay ------------------------------------------------------------


def aged(organisation: Any, side: str, today: dt.date) -> dict[str, Any]:
    from numo9.reports.aging import age_side, org_aging

    edges, basis = org_aging(organisation)
    aging = age_side(organisation, side, today, basis=basis, edges=edges)
    totals = aging.totals()
    counts = aging.counts()
    current = aging.buckets[0].key
    owed = [a for row in aging.rows.values() for a in row.items if a.item.outstanding > ZERO]
    slug = "aged-receivables-summary" if side == "receivables" else "aged-payables-summary"
    org = organisation.public_id
    return {
        "total": money(aging.total),
        "overdue": money(sum((v for k, v in totals.items() if k != current), ZERO)),
        "open_count": len(owed),
        "overdue_count": sum(1 for a in owed if a.bucket != current),
        "buckets": [
            {"key": b.key, "label": b.label, "amount": money(totals[b.key]), "count": counts[b.key]}
            for b in aging.buckets
        ],
        "basis": basis,
        "href": f"/o/{org}/reports/{slug}?as_of={today.isoformat()}",
    }


# ---- P&L snapshot ----------------------------------------------------------------------------

INCOME_SECTIONS = ("revenue", "other_income")


def pnl_snapshot(organisation: Any, today: dt.date, period: str = "mtd") -> dict[str, Any]:
    from numo9.reports.parameters import DateRange
    from numo9.reports.statements import PNL_SECTIONS, fiscal_start, net_income, pnl_figures

    start = _month_start(today) if period == "mtd" else fiscal_start(organisation, today)
    span = DateRange(start, today)
    data = pnl_figures([span])
    income = ZERO
    expenses = ZERO
    for key, _name, _subtypes, _sign in PNL_SECTIONS:
        total = sum((figures[0] for _account, figures in data.sections[key]), ZERO)
        if key in INCOME_SECTIONS:
            income += total
        else:
            expenses += total
    [net] = net_income(data)
    org = organisation.public_id
    return {
        "period": period,
        "date_from": start.isoformat(),
        "date_to": today.isoformat(),
        "income": money(income),
        "expenses": money(expenses),
        "net": money(net),
        "href": (
            f"/o/{org}/reports/profit-and-loss?preset=custom"
            f"&date_from={start.isoformat()}&date_to={today.isoformat()}"
        ),
    }


# ---- watchlist -------------------------------------------------------------------------------


def account_watchlist(organisation: Any, today: dt.date, accounts: list[str]) -> dict[str, Any]:
    from numo9.ledger.models import Account
    from numo9.reports.aggregation import balances_at

    chosen = {str(a.public_id): a for a in Account.objects.filter(public_id__in=accounts or [])}
    ids = [a.pk for a in chosen.values()]
    balances = balances_at([today], accounts=ids) if ids else {}
    org = organisation.public_id
    rows = []
    for public_id in accounts or []:
        account = chosen.get(public_id)
        if account is None:
            continue  # archived or deleted since it was chosen
        rows.append(
            {
                "id": public_id,
                "code": account.code,
                "name": account.name,
                "type": account.type,
                "balance": money(balances.get(account.pk, [ZERO])[0]),
                "href": (
                    f"/o/{org}/reports/account-activity?preset=this_financial_year"
                    f"&account={account.code}"
                ),
            }
        )
    return {"accounts": rows, "href": f"/o/{org}/reports/trial-balance?as_of={today.isoformat()}"}


# ---- dispatch --------------------------------------------------------------------------------

Service = Callable[[Any, Any, dict[str, Any], dt.date], dict[str, Any]]

SERVICES: dict[str, Service] = {
    "bank_cash": lambda org, user, s, today: bank_cash(org, today),
    "cash_in_out": lambda org, user, s, today: cash_in_out(org, today, int(s.get("months", 6))),
    "invoices_owed": lambda org, user, s, today: aged(org, "receivables", today),
    "bills_to_pay": lambda org, user, s, today: aged(org, "payables", today),
    "pnl_snapshot": lambda org, user, s, today: pnl_snapshot(org, today, s.get("period", "mtd")),
    "account_watchlist": lambda org, user, s, today: account_watchlist(
        org, today, list(s.get("accounts") or [])
    ),
}


def register_service(key: str, service: Service) -> None:
    SERVICES[key] = service


def widget_data(
    key: str,
    organisation: Any,
    user: Any,
    settings: dict[str, Any] | None = None,
    today: dt.date | None = None,
) -> dict[str, Any]:
    """One widget's figures (module docstring); ``KeyError`` for a widget without a service."""
    from django.utils import timezone

    from numo9.contacts.models import organisation_today

    service = SERVICES[key]
    day = today or organisation_today(organisation)
    with org_context(organisation):
        body = service(organisation, user, dict(settings or {}), day)
    return {
        "widget": key,
        "as_of": day.isoformat(),
        "computed_at": timezone.now().isoformat(),
        **body,
    }
