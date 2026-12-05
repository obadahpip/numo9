"""Building the tax-purpose statements (K-08): the figures of each book, rendered through the
layouts of ``numo9.corptax.statements``.

``build(organisation, report_id, tax_year, view)`` → ``TaxStatement``: the rows in the layout's
order and, in ``extras``, what the screen shows beside them.

**Income statement (K-08-T03).** ``income_figures(book, start, end)`` reads the book's income
statement for the tax year (K-02 ``pnl_figures``, read through the book-aware layer): one row
per account under its section, gross profit and **net income for tax** — in the tax book, its net
income (= K-07's tax NI: CCA instead of amortization, non-deductible amounts removed); in the
accounting book, accounting net income (booked income taxes included, as Schedule 1 starts).
``adjustment_groups(start, end)`` groups the book-tax differences of the year by Schedule 1
category (K-07 ``schedule1``: additions and deductions by their effect on net income for tax,
each with its journals) and says which accounts each category touches and by how much
(``accounts``: account code → amount as the statement shows it on that line).

**Income-tax line (K-08-T04).** ``income_tax`` is the G-08 computation's total tax (federal +
provincial) through ``numo9.corptax.feed.tax_line``: the latest confirmed version of the tax year;
without one, the latest draft — the line is then labelled "Income tax — draft estimate" and a
``tax_statements.draft_estimate`` warning says so; without any computation, 0.00 with the info
``tax_statements.no_computation``. **Net income after tax** = net income for tax − income tax.
The summary behind the line (``extras["tax_line"]``) feeds the screen's info popover.

**Balance sheet (K-08-T05).** ``balance_figures_for(book, end, …)`` reads the book's balances at
the tax year end (K-02 ``balance_figures``: retained earnings = the account + earnings before the
financial year, current-year earnings computed) and lays them out. The provision journals G-08
posts are accounting-book only, so the **tax** book carries no income tax: the tax balance sheet
adds it back where the accounting book has it — **current income tax payable** = the income-tax
payable account (G-08's provision account, default 2150) + the year's income tax (the T04 line)
+ the provisions of earlier years; **current year earnings after tax** = the tax book's
current-year earnings − the year's income tax; **retained earnings** − the earlier years'
provisions. Both sides move by the same amounts, so the tax balance sheet balances whenever the
tax book does (``total:assets`` = ``total:liabilities_and_equity``; an imbalance is the error
``tax_statements.bs_out_of_balance``). The accounting column shows the payable account as booked.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.reports.engine import ReportRow

from .statements import (
    IS_LAYOUT,
    TAX_IS,
    ZERO,
    Figures,
    LayoutLine,
    layout_of,
    render,
)


@dataclass
class TaxStatement:
    report_id: str
    tax_year: int
    view: str
    start: dt.date
    end: dt.date
    rows: list[ReportRow]
    extras: dict[str, Any] = field(default_factory=dict)


def _label(account: Any) -> str:
    return f"{account.code} · {account.name}"


def _sections(layout: tuple[LayoutLine, ...]) -> list[LayoutLine]:
    return [line for line in layout if line.kind == "section" and line.subtypes]


# ---- income statement (K-08-T03) ------------------------------------------------------------


def income_figures(book: str, start: dt.date, end: dt.date) -> tuple[Figures, dict[str, int]]:
    """The book's income statement as layout figures, and each account row's sign (inside the
    organisation's context)."""
    from numo9.reports.parameters import DateRange
    from numo9.reports.statements import net_income, pnl_figures

    data = pnl_figures([DateRange(start, end)], book)
    by_account: dict[int, list[Decimal]] = {}
    for rows in data.sections.values():
        for account, values in rows:
            by_account[account.pk] = values
    accounts = sorted(
        {account.pk: account for rows in data.sections.values() for account, _v in rows}.values(),
        key=lambda a: a.code,
    )
    figures = Figures(1)
    signs: dict[str, int] = {}
    drill_columns = [{"from": start, "to": end}]
    totals: dict[str, Decimal] = {}
    for line in _sections(IS_LAYOUT):
        members = [a for a in accounts if a.subtype in line.subtypes]
        rows_out = []
        for account in members:
            key = f"account:{account.code}"
            signs[key] = line.sign
            rows_out.append(
                ReportRow(
                    key,
                    _label(account),
                    values=list(by_account[account.pk]),
                    level=1,
                    drill={"account": account.code, "book": book, "columns": drill_columns},
                )
            )
        figures.accounts[line.key] = rows_out
        totals[line.key] = sum((r.values[0] or ZERO for r in rows_out), ZERO)
    gross = totals["section:revenue"] - totals["section:cost_of_sales"]
    figures.values["gross_profit"] = [gross]
    figures.values["net_income_for_tax"] = [net_income(data)[0]]
    return figures, signs


@dataclass
class AdjustmentGroup:
    """One Schedule 1 category's book-tax differences of the year."""

    key: str
    label: str
    schedule1_line: str
    kind: str  # addition | deduction (its effect on net income for tax)
    amount: Decimal  # positive
    journals: list[dict[str, Any]]
    #: account code → the difference on that statement line (tax − accounting, as shown).
    accounts: dict[str, Decimal] = field(default_factory=dict)

    @property
    def effect(self) -> Decimal:
        return self.amount if self.kind == "addition" else -self.amount

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "schedule1_line": self.schedule1_line,
            "kind": self.kind,
            "amount": f"{self.amount:.2f}",
            "journals": list(self.journals),
            "accounts": {code: f"{value:.2f}" for code, value in self.accounts.items()},
        }


def account_effects(start: dt.date, end: dt.date) -> dict[str, dict[str, Decimal]]:
    """Category key → account code → effect on net income for tax of the one-book P&L lines (an
    accounting-only debit adds back, a tax-only debit deducts — as K-07 ``schedule1``)."""
    from numo9.ledger import balances
    from numo9.ledger.models import Account, Book
    from numo9.reports.book_reconciliation import PL_TYPES, UNCATEGORISED

    pl = list(
        Account.objects.filter(deleted_at__isnull=True, type__in=PL_TYPES).values_list(
            "pk", flat=True
        )
    )
    out: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
    for book, sign in ((Book.ACCOUNTING, 1), (Book.TAX, -1)):
        lines = balances.posted_lines(
            book, date_from=start, date_to=end, accounts=pl, one_book_only=True
        ).values_list("tax_category__key", "account__code", "debit", "credit")
        for key, code, debit, credit in lines:
            out[key or UNCATEGORISED[book]][code] += sign * (debit - credit)
    return {key: dict(codes) for key, codes in out.items()}


def adjustment_groups(
    organisation: Any, start: dt.date, end: dt.date, signs: dict[str, int]
) -> tuple[list[AdjustmentGroup], Any]:
    """The year's Schedule 1 categories with their accounts (module docstring) and the K-07
    ``Schedule1`` they come from (inside the organisation's context)."""
    from numo9.reports.book_reconciliation import schedule1

    schedule = schedule1(organisation, date_from=start, date_to=end)
    effects = account_effects(start, end)
    groups: list[AdjustmentGroup] = []
    for kind, lines in (("addition", schedule.additions), ("deduction", schedule.deductions)):
        for line in lines:
            accounts = {
                code: -signs.get(f"account:{code}", 1) * effect
                for code, effect in sorted(effects.get(line.key, {}).items())
                if effect != ZERO
            }
            groups.append(
                AdjustmentGroup(
                    key=line.key,
                    label=line.label,
                    schedule1_line=line.schedule1_line,
                    kind=kind,
                    amount=Decimal(line.amount),
                    journals=[cause.as_dict() for cause in line.causes],
                    accounts=accounts,
                )
            )
    return groups, schedule


def row_explanations(groups: list[AdjustmentGroup]) -> dict[str, list[dict[str, Any]]]:
    """Statement row key → the categories that explain its adjustment."""
    out: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for group in groups:
        for code, amount in group.accounts.items():
            out[f"account:{code}"].append(
                {
                    "category": group.key,
                    "label": group.label,
                    "schedule1_line": group.schedule1_line,
                    "amount": f"{amount:.2f}",
                }
            )
    return dict(out)


def income_tax_values(figures: Figures, line: Any) -> None:
    """The income-tax line and net income after tax on one book's figures (K-08-T04)."""
    before = figures.values["net_income_for_tax"][0] or ZERO
    figures.values["income_tax"] = [line.amount]
    figures.values["net_income_after_tax"] = [before - line.amount]
    if line.status == "draft":
        figures.labels["income_tax"] = _("Income tax — draft estimate")
    elif line.status == "none":
        figures.labels["income_tax"] = _("Income tax — not computed yet")


def tax_line_alerts(line: Any) -> list[dict[str, Any]]:
    if line.status == "draft":
        return [
            {
                "code": "tax_statements.draft_estimate",
                "level": "warning",
                "message": _(
                    "Draft estimate — the %(year)s corporate tax computation isn't confirmed yet "
                    "(version %(version)s). The income tax shown is an estimate for accountant "
                    "review."
                )
                % {"year": line.tax_year, "version": line.version},
            }
        ]
    if line.status == "none":
        return [
            {
                "code": "tax_statements.no_computation",
                "level": "info",
                "message": _(
                    "There's no corporate tax computation for %(year)s yet — the income tax line "
                    "shows 0.00."
                )
                % {"year": line.tax_year},
            }
        ]
    return []


def build_income(
    organisation: Any, tax_year: int, view: str, start: dt.date, end: dt.date
) -> TaxStatement:
    from numo9.ledger.models import Book

    from .feed import tax_line

    tax, signs = income_figures(Book.TAX, start, end)
    groups, schedule = adjustment_groups(organisation, start, end, signs)
    line = tax_line(organisation, tax_year)
    income_tax_values(tax, line)
    rows = render(IS_LAYOUT, tax)
    extras: dict[str, Any] = {
        "adjustments": [group.as_dict() for group in groups],
        "schedule1": {
            "accounting_net_income": f"{schedule.accounting_net_income:.2f}",
            "total_additions": f"{schedule.total_additions:.2f}",
            "total_deductions": f"{schedule.total_deductions:.2f}",
            "tax_net_income": f"{schedule.tax_net_income:.2f}",
            "reconciled": schedule.difference == ZERO,
        },
        "explanations": row_explanations(groups),
        "tax_line": line.as_dict(),
        "alerts": tax_line_alerts(line),
    }
    return TaxStatement(TAX_IS, tax_year, view, start, end, rows, extras)


# ---- balance sheet (K-08-T05) ---------------------------------------------------------------


@dataclass
class IncomeTaxOnBalanceSheet:
    """What the tax balance sheet adds for income tax (module docstring)."""

    payable_account: Any
    current_year: Decimal  # the year's income tax (the T04 line)
    earlier_years: Decimal  # provisions posted for earlier years (accounting book)


def earlier_provisions(organisation: Any, start: dt.date) -> Decimal:
    """Σ of the provision journals G-08 posted (accounting book) dated before ``start``."""
    from .feed import provision_posted_total

    return provision_posted_total(organisation, dt.date(1900, 1, 1), start - dt.timedelta(days=1))


def balance_figures_for(
    organisation: Any, book: str, end: dt.date, income_tax: IncomeTaxOnBalanceSheet
) -> Figures:
    """The book's balance sheet at ``end`` as layout figures (module docstring)."""
    from numo9.reports.statements import balance_figures

    from .statements import BS_LAYOUT

    data = balance_figures(organisation, [end], book)
    payable = income_tax.payable_account
    figures = Figures(1)
    drill_columns = [{"to": end}]

    def balance(account: Any) -> Decimal:
        return data.balances.get(account.pk, [ZERO])[0]

    for line in _sections(BS_LAYOUT):
        rows_out = []
        for account in data.accounts:
            if account.subtype not in line.subtypes:
                continue
            if payable is not None and account.pk == payable.pk:
                continue  # shown as the current income tax payable line
            value = line.sign * balance(account)
            if value == ZERO:
                continue
            nested = account.subtype == "accumulated_amortisation"
            rows_out.append(
                ReportRow(
                    f"account:{account.code}",
                    _label(account),
                    values=[value],
                    level=line.level + (2 if nested else 1),
                    drill={"account": account.code, "book": book, "columns": drill_columns},
                )
            )
        figures.accounts[line.key] = rows_out
    on_books = -balance(payable) if payable is not None else ZERO
    added = income_tax.current_year + income_tax.earlier_years if book == "tax" else ZERO
    figures.values["current_tax_payable"] = [on_books + added]
    re_accounts = [a for a in data.accounts if a.subtype == "retained_earnings"]
    cye_accounts = [a for a in data.accounts if a.subtype == "current_year_earnings"]
    retained = data.retained[0] - sum((balance(a) for a in re_accounts), ZERO)
    current = data.current_year[0] - sum((balance(a) for a in cye_accounts), ZERO)
    if book == "tax":
        retained -= income_tax.earlier_years
        current -= income_tax.current_year
    figures.values["retained_earnings"] = [retained]
    figures.values["current_year_earnings"] = [current]
    return figures


def balance_totals(rows: list[ReportRow]) -> list[ReportRow]:
    """Fill the grand totals (assets, liabilities, liabilities and equity) from the section
    totals the layout rendered."""
    by_key = {row.key: row for row in rows}
    width = max((len(r.values) for r in rows), default=1)

    def get(key: str) -> list[Decimal]:
        row = by_key.get(key)
        return [(v or ZERO) for v in row.values] if row is not None else [ZERO] * width

    def add(*keys: str) -> list[Decimal | None]:
        found = [get(key) for key in keys]
        return [sum((f[i] for f in found), ZERO) for i in range(width)]

    grand = {
        "total:assets": add(
            "total:current_assets", "total:capital_assets", "total:other_non_current_assets"
        ),
        "total:liabilities": add("total:current_liabilities", "total:long_term_liabilities"),
    }
    grand["total:liabilities_and_equity"] = [
        (a or ZERO) + (b or ZERO)
        for a, b in zip(grand["total:liabilities"], get("total:equity"), strict=True)
    ]
    for row in rows:
        if row.key in grand:
            row.values = list(grand[row.key])
    return rows


def balance_alerts(rows: list[ReportRow], labels: list[str]) -> list[dict[str, Any]]:
    by_key = {row.key: row for row in rows}
    found = []
    assets = by_key["total:assets"].values
    other = by_key["total:liabilities_and_equity"].values
    for label, a, b in zip(labels, assets, other, strict=True):
        if (a or ZERO) != (b or ZERO):
            found.append(
                {
                    "code": "tax_statements.bs_out_of_balance",
                    "level": "error",
                    "message": _(
                        "%(column)s: assets %(assets)s don't equal liabilities and equity "
                        "%(other)s."
                    )
                    % {"column": label, "assets": f"{a:.2f}", "other": f"{b:.2f}"},
                    "detail": {"difference": f"{(a or ZERO) - (b or ZERO):.2f}"},
                }
            )
    return found


def income_tax_on_balance_sheet(
    organisation: Any, line: Any, start: dt.date
) -> IncomeTaxOnBalanceSheet:
    from .provision import default_accounts

    _expense, payable = default_accounts(organisation)
    return IncomeTaxOnBalanceSheet(payable, line.amount, earlier_provisions(organisation, start))


def build_balance(
    organisation: Any, tax_year: int, view: str, start: dt.date, end: dt.date
) -> TaxStatement:
    from numo9.ledger.models import Book

    from .feed import tax_line
    from .statements import BS_LAYOUT, TAX_BS

    line = tax_line(organisation, tax_year)
    income_tax = income_tax_on_balance_sheet(organisation, line, start)
    tax = balance_figures_for(organisation, Book.TAX, end, income_tax)
    rows = balance_totals(render(BS_LAYOUT, tax))
    alerts = [*tax_line_alerts(line), *balance_alerts(rows, [str(_("Tax"))])]
    extras: dict[str, Any] = {
        "tax_line": line.as_dict(),
        "income_tax": {
            "payable_account": None
            if income_tax.payable_account is None
            else {
                "code": income_tax.payable_account.code,
                "name": str(income_tax.payable_account.name),
            },
            "current_year": f"{income_tax.current_year:.2f}",
            "earlier_years": f"{income_tax.earlier_years:.2f}",
        },
        "alerts": alerts,
    }
    return TaxStatement(TAX_BS, tax_year, view, start, end, rows, extras)


def build(organisation: Any, report_id: str, tax_year: int, view: str) -> TaxStatement:
    from numo9.tenancy.context import org_context

    from .computation import year_dates

    dates = year_dates(organisation, tax_year)
    with org_context(organisation):
        if report_id == TAX_IS:
            return build_income(organisation, tax_year, view, dates.start, dates.end)
        layout_of(report_id)  # an unknown statement is refused
        return build_balance(organisation, tax_year, view, dates.start, dates.end)
