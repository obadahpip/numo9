"""Book Reconciliation (K-07-T11, ADR-0008 §2): accounting book → tax book, by account, with the
journals that cause each difference.

``book_reconciliation(organisation, date_from=…, date_to=…)`` → ``Reconciliation``:

- ``accounts`` — every account with a book-tax difference, in chart order: the **accounting**
  balance, the **accounting-only** lines (``book = accounting``), the **tax-only** lines
  (``book = tax``), the **tax** balance and ``difference`` = accounting − accounting-only +
  tax-only − tax, which is 0.00 by construction of the two books (a non-zero figure means the books
  drifted: the release gate K-07-T20 and the exceptions rule K-07-T21 look for it). Revenue and
  expense accounts show the period's movement (``date_from``…``date_to``), balance-sheet accounts
  the balance at ``date_to``; amounts are debit − credit;
- each account's ``causes`` — the posted journals whose one-book lines make the difference
  (number, date, journal type, book, amount, the Schedule 1 category of K-07-T04);
- ``summary`` — accounting net income, the adjustments (tax NI − accounting NI as the
  differences give it), tax net income — the two income statements (K-02 ``pnl_figures``) — and
  ``difference``: tax NI from the statement − (accounting NI + adjustments), 0.00 when the
  reconciliation nets against the two P&Ls.

``schedule1(organisation, date_from=…, date_to=…)`` (K-07-T12) → ``Schedule1``: the same
differences on revenue and expense accounts as a T2 Schedule 1 — accounting NI, additions and
deductions grouped by tax adjustment category (by their effect on tax NI), tax NI from the tax
book's income statement and the difference (0.00).

Every figure is read through the book-aware layer (``numo9.ledger.balances``). Call inside the
organisation's context.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _lazy

from numo9.ledger import balances
from numo9.ledger.models import Book

from .engine import (
    Column,
    ParamSpec,
    ReportDefinition,
    ReportResult,
    ReportRow,
    log,
    register,
)

ZERO = Decimal("0.00")
PL_TYPES = ("revenue", "expense")


@dataclass
class Cause:
    """One journal's one-book lines on an account."""

    entry: Any
    book: str
    amount: Decimal  # debit − credit of its lines of that book on the account
    category: Any = None  # a TaxAdjustmentCategory, when the lines name one

    def as_dict(self) -> dict[str, Any]:
        return {
            "entry": str(self.entry.public_id),
            "number": self.entry.number,
            "date": self.entry.date.isoformat(),
            "journal_type": self.entry.journal_type,
            "narration": self.entry.narration,
            "book": self.book,
            "amount": f"{self.amount:.2f}",
            "category": None
            if self.category is None
            else {"key": self.category.key, "name": str(self.category.name)},
        }


@dataclass
class AccountRow:
    account: Any
    accounting: Decimal
    accounting_only: Decimal
    tax_only: Decimal
    tax: Decimal
    causes: list[Cause] = field(default_factory=list)

    @property
    def is_pl(self) -> bool:
        return self.account.type in PL_TYPES

    @property
    def difference(self) -> Decimal:
        return self.accounting - self.accounting_only + self.tax_only - self.tax

    def as_dict(self) -> dict[str, Any]:
        return {
            "account": {
                "id": str(self.account.public_id),
                "code": self.account.code,
                "name": self.account.name,
                "type": self.account.type,
            },
            "section": "profit_and_loss" if self.is_pl else "balance_sheet",
            "accounting": f"{self.accounting:.2f}",
            "accounting_only": f"{self.accounting_only:.2f}",
            "tax_only": f"{self.tax_only:.2f}",
            "tax": f"{self.tax:.2f}",
            "difference": f"{self.difference:.2f}",
            "causes": [cause.as_dict() for cause in self.causes],
        }


@dataclass
class Summary:
    accounting_net_income: Decimal
    adjustments: Decimal
    tax_net_income: Decimal

    @property
    def difference(self) -> Decimal:
        return self.tax_net_income - (self.accounting_net_income + self.adjustments)

    def as_dict(self) -> dict[str, Any]:
        return {
            "accounting_net_income": f"{self.accounting_net_income:.2f}",
            "adjustments": f"{self.adjustments:.2f}",
            "tax_net_income": f"{self.tax_net_income:.2f}",
            "difference": f"{self.difference:.2f}",
            "reconciled": self.difference == ZERO,
        }


@dataclass
class Reconciliation:
    date_from: dt.date
    date_to: dt.date
    accounts: list[AccountRow]
    summary: Summary

    @property
    def drift(self) -> list[AccountRow]:
        """Accounts whose four columns don't add up (the books drifted)."""
        return [row for row in self.accounts if row.difference != ZERO]

    @property
    def reconciled(self) -> bool:
        return not self.drift and self.summary.difference == ZERO

    def as_dict(self) -> dict[str, Any]:
        return {
            "date_from": self.date_from.isoformat(),
            "date_to": self.date_to.isoformat(),
            "summary": self.summary.as_dict(),
            "accounts": [row.as_dict() for row in self.accounts],
            "reconciled": self.reconciled,
        }


def _split(
    pl: list[int], other: list[int], date_from: dt.date, date_to: dt.date, **kw: Any
) -> dict[int, Decimal]:
    """Balances of ``pl`` accounts over the period and of the others at ``date_to``."""
    found = dict(balances.balances(accounts=pl, date_from=date_from, as_of=date_to, **kw))
    found.update(balances.balances(accounts=other, as_of=date_to, **kw))
    return found


def _causes(
    one_book: dict[int, Decimal], pl: set[int], date_from: dt.date, date_to: dt.date
) -> dict[int, list[Cause]]:
    """The journals of the one-book lines, per account, by date and number."""
    if not one_book:
        return {}
    grouped: dict[tuple[int, int, str, int | None], Decimal] = defaultdict(lambda: ZERO)
    entries: dict[int, Any] = {}
    categories: dict[int, Any] = {}
    for book in balances.BOOKS:
        lines = balances.posted_lines(
            book, date_to=date_to, accounts=list(one_book), one_book_only=True
        ).select_related("entry", "tax_category")
        for line in lines:
            if line.account_id in pl and line.date is not None and line.date < date_from:
                continue
            key = (line.account_id, line.entry_id, line.book, line.tax_category_id)
            grouped[key] += line.debit - line.credit
            entries[line.entry_id] = line.entry
            if line.tax_category is not None:
                categories[line.tax_category.pk] = line.tax_category
    out: dict[int, list[Cause]] = defaultdict(list)
    for (account_id, entry_id, book, category_id), amount in grouped.items():
        out[account_id].append(
            Cause(
                entries[entry_id],
                book,
                amount,
                categories.get(category_id) if category_id is not None else None,
            )
        )
    for causes in out.values():
        causes.sort(key=lambda c: (c.entry.date, c.entry.number or 0, c.book))
    return out


def book_reconciliation(
    organisation: Any, *, date_from: dt.date, date_to: dt.date, include_all: bool = False
) -> Reconciliation:
    """The reconciliation (module docstring); ``include_all`` lists accounts without a
    difference too."""
    from numo9.ledger.models import Account

    from .parameters import DateRange
    from .statements import net_income, pnl_figures

    accounts = list(Account.objects.filter(deleted_at__isnull=True).order_by("code"))
    pl = [a.pk for a in accounts if a.type in PL_TYPES]
    other = [a.pk for a in accounts if a.type not in PL_TYPES]
    accounting = _split(pl, other, date_from, date_to, book=Book.ACCOUNTING)
    tax = _split(pl, other, date_from, date_to, book=Book.TAX)
    accounting_only = _split(
        pl, other, date_from, date_to, book=Book.ACCOUNTING, one_book_only=True
    )
    tax_only = _split(pl, other, date_from, date_to, book=Book.TAX, one_book_only=True)
    pl_set = set(pl)
    causes = _causes({**accounting_only, **tax_only}, pl_set, date_from, date_to)
    rows = []
    for account in accounts:
        row = AccountRow(
            account,
            accounting.get(account.pk, ZERO),
            accounting_only.get(account.pk, ZERO),
            tax_only.get(account.pk, ZERO),
            tax.get(account.pk, ZERO),
            causes.get(account.pk, []),
        )
        differs = bool(row.accounting_only or row.tax_only or row.difference or row.causes)
        if differs or (include_all and (row.accounting or row.tax)):
            rows.append(row)
    span = [DateRange(date_from, date_to)]
    accounting_ni = net_income(pnl_figures(span, Book.ACCOUNTING))[0]
    tax_ni = net_income(pnl_figures(span, Book.TAX))[0]
    # Net income is credit-positive: an accounting-only debit (book amortization) adds back, a
    # tax-only debit (CCA) deducts.
    adjustments = sum((row.accounting_only - row.tax_only for row in rows if row.is_pl), ZERO)
    return Reconciliation(date_from, date_to, rows, Summary(accounting_ni, adjustments, tax_ni))


# ---- Schedule 1-style net income reconciliation (K-07-T12) ------------------------------------

#: Group keys of one-book P&L lines without a category (ADR-0008 §1).
UNCATEGORISED = {Book.ACCOUNTING: "accounting_only", Book.TAX: "tax_only"}


@dataclass
class ScheduleLine:
    """One Schedule 1 line: a category (or an uncategorised group) and its effect on tax NI."""

    key: str
    label: str
    schedule1_line: str
    amount: Decimal  # positive: added (an addition) or deducted (a deduction)
    causes: list[Cause] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "schedule1_line": self.schedule1_line,
            "amount": f"{self.amount:.2f}",
            "journals": [cause.as_dict() for cause in self.causes],
        }


@dataclass
class Schedule1:
    date_from: dt.date
    date_to: dt.date
    accounting_net_income: Decimal
    additions: list[ScheduleLine]
    deductions: list[ScheduleLine]
    tax_net_income: Decimal  # from the tax book's income statement

    @property
    def total_additions(self) -> Decimal:
        return sum((line.amount for line in self.additions), ZERO)

    @property
    def total_deductions(self) -> Decimal:
        return sum((line.amount for line in self.deductions), ZERO)

    @property
    def computed_tax_net_income(self) -> Decimal:
        return self.accounting_net_income + self.total_additions - self.total_deductions

    @property
    def difference(self) -> Decimal:
        return self.tax_net_income - self.computed_tax_net_income

    def as_dict(self) -> dict[str, Any]:
        return {
            "date_from": self.date_from.isoformat(),
            "date_to": self.date_to.isoformat(),
            "accounting_net_income": f"{self.accounting_net_income:.2f}",
            "additions": [line.as_dict() for line in self.additions],
            "total_additions": f"{self.total_additions:.2f}",
            "deductions": [line.as_dict() for line in self.deductions],
            "total_deductions": f"{self.total_deductions:.2f}",
            "computed_tax_net_income": f"{self.computed_tax_net_income:.2f}",
            "tax_net_income": f"{self.tax_net_income:.2f}",
            "difference": f"{self.difference:.2f}",
            "reconciled": self.difference == ZERO,
        }


def schedule1(organisation: Any, *, date_from: dt.date, date_to: dt.date) -> Schedule1:
    """Accounting NI → additions → deductions → tax NI, the book-tax differences on revenue and
    expense accounts grouped by their Schedule 1 category (K-07-T04). A group goes under
    additions or deductions by its **effect** on tax NI (an accounting-only debit — book
    amortization — adds back; a tax-only debit — CCA — deducts); one-book lines without a
    category are grouped as "Accounting-only entries" / "Tax-only entries (no category)"."""
    from numo9.ledger.models import Account

    from .parameters import DateRange
    from .statements import net_income, pnl_figures

    pl = list(
        Account.objects.filter(deleted_at__isnull=True, type__in=PL_TYPES).values_list(
            "pk", flat=True
        )
    )
    effects: dict[str, Decimal] = defaultdict(lambda: ZERO)
    causes: dict[str, list[Cause]] = defaultdict(list)
    meta: dict[str, tuple[str, str, int]] = {}
    categories: dict[str, Any] = {}
    for book, sign in ((Book.ACCOUNTING, 1), (Book.TAX, -1)):
        lines = balances.posted_lines(
            book, date_from=date_from, date_to=date_to, accounts=pl, one_book_only=True
        ).select_related("entry", "tax_category")
        per_entry: dict[tuple[str, int], Decimal] = defaultdict(lambda: ZERO)
        entries: dict[int, Any] = {}
        for line in lines:
            category = line.tax_category
            if category is not None:
                key = category.key
                categories[key] = category
                meta[key] = (str(category.label), category.schedule1_line, category.sort)
            else:
                key = UNCATEGORISED[book]
                meta[key] = (
                    str(
                        _("Accounting-only entries (no category)")
                        if book == Book.ACCOUNTING
                        else _("Tax-only entries (no category)")
                    ),
                    "",
                    10_000,
                )
            net = line.debit - line.credit
            effects[key] += sign * net
            per_entry[(key, line.entry_id)] += net
            entries[line.entry_id] = line.entry
        for (key, entry_id), amount in per_entry.items():
            causes[key].append(Cause(entries[entry_id], book, amount, categories.get(key)))
    additions: list[ScheduleLine] = []
    deductions: list[ScheduleLine] = []
    for key in sorted(effects, key=lambda k: (meta[k][2], k)):
        effect = effects[key]
        if effect == ZERO:
            continue
        label, line_no, _sort = meta[key]
        group = sorted(causes[key], key=lambda c: (c.entry.date, c.entry.number or 0))
        target = additions if effect > ZERO else deductions
        target.append(ScheduleLine(key, label, line_no, abs(effect), group))
    span = [DateRange(date_from, date_to)]
    return Schedule1(
        date_from,
        date_to,
        net_income(pnl_figures(span, Book.ACCOUNTING))[0],
        additions,
        deductions,
        net_income(pnl_figures(span, Book.TAX))[0],
    )


# ---- the report (catalogue, runner, exports) -------------------------------------------------


def reconciliation_alerts(data: Reconciliation) -> list[dict[str, Any]]:
    """An ``error`` alert when the books drifted (the banner and ``reports.integrity_failed``)."""
    if data.reconciled:
        return []
    drift = data.summary.difference + sum((row.difference for row in data.drift), ZERO)
    return [
        {
            "code": "reports.books_out_of_balance",
            "level": "error",
            "message": _(
                "The two books don't reconcile: %(amount)s isn't explained by accounting-only or "
                "tax-only entries."
            )
            % {"amount": f"{drift:.2f}"},
            "detail": {"difference": f"{drift:.2f}"},
        }
    ]


@register
class BookReconciliationReport(ReportDefinition):
    """K-07-T11: the reconciliation as a report — one row per account with a difference, the
    summary as totals."""

    id = "book_reconciliation"
    cacheable = True  # K-07-T13
    slug = "book-reconciliation"
    name = _lazy("Book reconciliation")
    description = _lazy(
        "Accounting book to tax book by account: the accounting balance, accounting-only and "
        "tax-only entries, the tax balance and the journals behind each difference."
    )
    category = "financial"
    keywords = (_lazy("two books"), _lazy("tax book"), "conciliation des livres")
    params = (
        ParamSpec("date_from", "date", required=True),
        ParamSpec("date_to", "date", required=True),
    )

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [
            Column("accounting", _("Accounting book")),
            Column("accounting_only", _("Accounting only")),
            Column("tax_only", _("Tax only")),
            Column("tax", _("Tax book")),
        ]

    def query(self, organisation: Any, params: dict[str, Any]) -> Reconciliation:
        return book_reconciliation(
            organisation, date_from=params["date_from"], date_to=params["date_to"]
        )

    def rows(self, data: Reconciliation, params: dict[str, Any]) -> list[ReportRow]:
        out: list[ReportRow] = []
        for is_pl, label in ((True, _("Profit and loss")), (False, _("Balance sheet"))):
            mine = [row for row in data.accounts if row.is_pl is is_pl]
            if not mine:
                continue
            out.append(ReportRow(f"section:{'pl' if is_pl else 'bs'}", str(label), "section"))
            out.extend(
                ReportRow(
                    f"account:{row.account.code}",
                    f"{row.account.code} · {row.account.name}",
                    values=[row.accounting, row.accounting_only, row.tax_only, row.tax],
                    level=1,
                    drill={"account": row.account.code},
                )
                for row in mine
            )
        return out

    def summary_rows(self, data: Reconciliation) -> list[ReportRow]:
        summary = data.summary
        return [
            ReportRow(
                "accounting_net_income",
                _("Accounting net income"),
                "total",
                [summary.accounting_net_income, None, None, None],
            ),
            ReportRow(
                "adjustments", _("Adjustments"), "total", [None, None, None, summary.adjustments]
            ),
            ReportRow(
                "tax_net_income",
                _("Tax net income"),
                "total",
                [None, None, None, summary.tax_net_income],
            ),
            ReportRow(
                "difference", _("Difference"), "total", [None, None, None, summary.difference]
            ),
        ]

    def run(self, organisation: Any, raw: Any = None) -> ReportResult:
        from numo9.tenancy.context import org_context

        params = self.clean_params(raw)
        with org_context(organisation):
            data = self.query(organisation, params)
            rows = self.rows(data, params)
        alerts = reconciliation_alerts(data)
        for alert in alerts:
            log.error(
                "reports.integrity_failed",
                report=self.id,
                organisation=str(getattr(organisation, "public_id", "")),
                code=alert["code"],
                detail=alert["detail"],
            )
        return ReportResult(
            self, params, self.columns(params), rows, self.summary_rows(data), alerts
        )
