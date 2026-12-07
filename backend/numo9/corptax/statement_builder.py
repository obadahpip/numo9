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

**Capital assets at UCC (K-08-T06).** In the tax column, capital assets (C-01 sub-types fixed
asset, accumulated amortization, intangible) are not listed by account: one line per CCA class
shows the **Schedule 8 closing UCC** of the year (I-03 ``schedule8_feed`` — the same pools as the
CCA schedule and its export). What the tax book carries on those accounts but no pool holds (land,
goodwill, an opening UCC entered at conversion without its ledger, a claim not posted yet…) is a
separate line "Carrying amount not in a CCA pool" (tax-book carrying amount − total UCC), so the
balance sheet still balances; when it isn't 0.00 a ``tax_statements.ucc_difference`` warning says
so. ``ucc_reconciliation`` explains the difference: accounting net book value + book amortization
removed (accounting-only lines) + CCA claimed (tax-only lines) = tax-book carrying amount; UCC;
difference.

**Out of date (K-08-T10).** ``stale_block(organisation, line)`` → ``extras["stale"]``: the
computation behind the income-tax line is out of date when the ledger version moved on since it
was computed (``numo9.reports.cache.ledger_version`` ≠ the version G-08 checked — anything posted
after it), the CCA claim changed, an input was saved or (for a confirmed version) a newer draft
exists. Then ``stale`` is true with the reasons, the version the figures belong to and the
current ledger version, and a ``tax_statements.stale`` warning says it in words with each reason
— the screen's out-of-date banner. A year without a computation is never "stale" (its banner is
"no computation").

**Loss carry-forward (K-08-T07).** Both statements carry ``extras["loss_carry_forward"]``
(``feed.loss_carry_forward``): the non-capital losses carried forward at the year end — the
disclosure block under the tax balance sheet, and the "loss year" information on the income
statement (``tax_statements.loss_year`` when the year itself has a loss).
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _
from django.utils.translation import pgettext

from numo9.reports.engine import ReportRow

from .statement_explanations import annotate, explain
from .statement_side import assert_reconciled, side_by_side
from .statements import (
    IS_LAYOUT,
    SIDE_BY_SIDE,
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


def pnl_signs() -> dict[str, int]:
    """Row key → the sign its income-statement section shows it with, for every P&L account."""
    from numo9.ledger.models import Account

    by_subtype = {sub: line.sign for line in _sections(IS_LAYOUT) for sub in line.subtypes}
    return {
        f"account:{code}": by_subtype.get(subtype, 1)
        for code, subtype in Account.objects.filter(deleted_at__isnull=True).values_list(
            "code", "subtype"
        )
    }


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
    signs = {**pnl_signs(), **signs}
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


def stale_reason_text(reason: str) -> str:
    texts = {
        "ledger": _("entries were posted after the corporate tax was computed"),
        "cca": _("the CCA claim changed after the corporate tax was computed"),
        "marked": _("an input of the corporate tax computation changed"),
        "newer_draft": _("a newer draft computation exists than the confirmed one"),
    }
    return str(texts.get(reason, reason))


def stale_block(organisation: Any, line: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The out-of-date information and its alert (module docstring)."""
    from .versions import ledger_version_now

    reasons = list(line.stale_reasons) if line.status != "none" else []
    block = {
        "stale": bool(reasons),
        "reasons": [{"code": r, "text": stale_reason_text(r)} for r in reasons],
        "computed_ledger_version": line.ledger_version or None,
        "ledger_version": ledger_version_now(organisation),
        "version": line.version,
        "status": line.status,
    }
    if not reasons:
        return block, []
    message = _(
        "Out of date — %(reasons)s (version %(version)s). The income tax shown may no longer "
        "match the books: recompute the corporate tax."
    ) % {"reasons": "; ".join(stale_reason_text(r) for r in reasons), "version": line.version}
    return block, [
        {
            "code": "tax_statements.stale",
            "level": "warning",
            "message": message,
            "detail": {"reasons": reasons},
        }
    ]


def loss_alerts(line: Any) -> list[dict[str, Any]]:
    if line.loss_created <= ZERO:
        return []
    return [
        {
            "code": "tax_statements.loss_year",
            "level": "info",
            "message": _(
                "Loss year — net income for tax is a loss of %(loss)s: income tax 0.00, the loss "
                "is carried forward (see the loss carry-forward disclosure)."
            )
            % {"loss": f"{line.loss_created:.2f}"},
        }
    ]


def cca_alerts(
    organisation: Any, tax_year: int, groups: list[AdjustmentGroup]
) -> list[dict[str, Any]]:
    """Edge case "no CCA claim yet" (K-08 card): book amortization is added back but no CCA is
    in the tax book — net income for tax is before any CCA (the claim isn't posted or doesn't
    exist yet)."""
    from numo9.assets.cca_feed import schedule8_feed

    keys = {group.key for group in groups}
    if "amortization" not in keys or "cca" in keys:
        return []
    feed = schedule8_feed(organisation, tax_year)
    if feed.posted:
        return []
    pending = Decimal(feed.claim_total)
    message = (
        _(
            "No CCA claimed for %(year)s yet — amortization is added back and CCA is 0.00. The "
            "claim of %(claim)s isn't posted: net income for tax will drop when it is."
        )
        % {"year": tax_year, "claim": f"{pending:.2f}"}
        if pending > ZERO
        else _(
            "No CCA claimed for %(year)s yet — amortization is added back and CCA is 0.00. Claim "
            "CCA on the CCA schedule if the corporation has depreciable property."
        )
        % {"year": tax_year}
    )
    return [{"code": "tax_statements.no_cca_claim", "level": "warning", "message": message}]


def build_income(
    organisation: Any, tax_year: int, view: str, start: dt.date, end: dt.date
) -> TaxStatement:
    from numo9.ledger.models import Book

    from .feed import loss_carry_forward, tax_line

    tax, signs = income_figures(Book.TAX, start, end)
    groups, schedule = adjustment_groups(organisation, start, end, signs)
    line = tax_line(organisation, tax_year)
    income_tax_values(tax, line)
    rows = render(IS_LAYOUT, tax)
    explanations = row_explanations(groups)
    # K-08-T09: the computed lines explain themselves too.
    explanations["net_income_for_tax"] = [
        {
            "category": "net_income_for_tax",
            "amount": f"{schedule.total_additions - schedule.total_deductions:.2f}",
        }
    ]
    explanations["income_tax"] = [{"category": "income_tax", "amount": f"{line.amount:.2f}"}]
    problems: list[dict[str, Any]] = []
    if view == SIDE_BY_SIDE:
        # K-08-T08: the accounting book beside it — booked income taxes above net income (added
        # back on Schedule 1), so its income-tax line is 0.00 and net income after tax is its NI.
        accounting, _signs = income_figures(Book.ACCOUNTING, start, end)
        accounting_ni = accounting.values["net_income_for_tax"][0] or ZERO
        accounting.values["income_tax"] = [ZERO]
        accounting.values["net_income_after_tax"] = [accounting_ni]
        rows = side_by_side(render(IS_LAYOUT, accounting), rows)
        expected = {
            row.key: sum((Decimal(e["amount"]) for e in explanations.get(row.key, [])), ZERO)
            for row in rows
            if row.key.startswith("account:")
        }
        expected["net_income_for_tax"] = schedule.total_additions - schedule.total_deductions
        expected["income_tax"] = line.amount
        problems = assert_reconciled(rows, expected, organisation)
    stale, stale_alerts = stale_block(organisation, line)
    adjustments = [group.as_dict() for group in groups]
    for item in adjustments:
        item["explanation"] = explain(item["key"])[1]
    extras: dict[str, Any] = {
        "adjustments": adjustments,
        "schedule1": {
            "accounting_net_income": f"{schedule.accounting_net_income:.2f}",
            "total_additions": f"{schedule.total_additions:.2f}",
            "total_deductions": f"{schedule.total_deductions:.2f}",
            "tax_net_income": f"{schedule.tax_net_income:.2f}",
            "reconciled": schedule.difference == ZERO,
        },
        "explanations": annotate(explanations),
        "tax_line": line.as_dict(),
        "loss_carry_forward": loss_carry_forward(organisation, tax_year).as_dict(),
        "stale": stale,
        "alerts": [
            *problems,
            *stale_alerts,
            *tax_line_alerts(line),
            *cca_alerts(organisation, tax_year, groups),
            *loss_alerts(line),
        ],
        "reconciled": not problems,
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


@dataclass
class UccReconciliation:
    """Capital assets from the accounting net book value to the UCC (K-08-T06), at the year end;
    amounts debit-positive."""

    accounting_nbv: Decimal
    accounting_only: Decimal  # Σ accounting-only lines (book amortization: negative)
    tax_only: Decimal  # Σ tax-only lines (CCA claimed: negative)
    classes: list[dict[str, Any]]
    ucc_total: Decimal
    claim_posted: bool
    claim_total: Decimal

    @property
    def tax_carrying(self) -> Decimal:
        return self.accounting_nbv - self.accounting_only + self.tax_only

    @property
    def difference(self) -> Decimal:
        return self.tax_carrying - self.ucc_total

    def as_dict(self) -> dict[str, Any]:
        return {
            "accounting_nbv": f"{self.accounting_nbv:.2f}",
            "book_amortization_removed": f"{-self.accounting_only:.2f}",
            "cca_claimed": f"{self.tax_only:.2f}",
            "tax_carrying_amount": f"{self.tax_carrying:.2f}",
            "ucc_total": f"{self.ucc_total:.2f}",
            "difference": f"{self.difference:.2f}",
            "classes": list(self.classes),
            "claim_posted": self.claim_posted,
            "claim_total": f"{self.claim_total:.2f}",
        }


def capital_accounts() -> list[Any]:
    from numo9.ledger.models import Account

    from .statements import CAPITAL_ASSETS

    return list(
        Account.objects.filter(deleted_at__isnull=True, subtype__in=CAPITAL_ASSETS).order_by("code")
    )


def ucc_reconciliation(organisation: Any, tax_year: int, end: dt.date) -> UccReconciliation:
    """The reconciliation (module docstring), inside the organisation's context."""
    from numo9.assets.cca_feed import schedule8_feed
    from numo9.assets.cca_report import class_label
    from numo9.ledger import balances
    from numo9.ledger.models import Book

    ids = [a.pk for a in capital_accounts()]

    def total(book: str, one_book_only: bool = False) -> Decimal:
        if not ids:
            return ZERO
        found = balances.balances(book, as_of=end, accounts=ids, one_book_only=one_book_only)
        return sum(found.values(), ZERO)

    feed = schedule8_feed(organisation, tax_year)

    @dataclass
    class _Pool:
        class_no: str

    classes = [
        {
            "class_no": line.class_no,
            "label": class_label(_Pool(line.class_no), end),  # type: ignore[arg-type]
            "opening_ucc": f"{line.opening_ucc:.2f}",
            "additions": f"{line.additions:.2f}",
            "dispositions": f"{line.dispositions:.2f}",
            "claim": f"{line.claim:.2f}",
            "closing_ucc": f"{line.closing_ucc:.2f}",
        }
        for line in feed.lines
    ]
    return UccReconciliation(
        accounting_nbv=total(Book.ACCOUNTING),
        accounting_only=total(Book.ACCOUNTING, True),
        tax_only=total(Book.TAX, True),
        classes=classes,
        ucc_total=Decimal(feed.closing_ucc_total),
        claim_posted=feed.posted,
        claim_total=Decimal(feed.claim_total),
    )


def ucc_rows(reconciliation: UccReconciliation, end: dt.date) -> list[ReportRow]:
    """The tax column's capital assets: one line per class, then what no pool holds."""
    rows = [
        ReportRow(
            f"ucc:{item['class_no']}",
            _("%(class)s — closing UCC") % {"class": item["label"]},
            values=[Decimal(item["closing_ucc"])],
            level=2,
        )
        for item in reconciliation.classes
    ]
    if reconciliation.difference != ZERO:
        rows.append(
            ReportRow(
                "ucc:outside",
                _("Carrying amount not in a CCA pool"),
                values=[reconciliation.difference],
                level=2,
            )
        )
    return rows


def ucc_alerts(reconciliation: UccReconciliation) -> list[dict[str, Any]]:
    if reconciliation.difference == ZERO:
        return []
    return [
        {
            "code": "tax_statements.ucc_difference",
            "level": "warning",
            "message": _(
                "The tax book carries %(carrying)s on capital asset accounts but the CCA pools "
                "hold %(ucc)s: %(difference)s isn't in a CCA pool (land, goodwill, an opening UCC "
                "without its ledger or a claim not posted yet). Review the CCA schedule."
            )
            % {
                "carrying": f"{reconciliation.tax_carrying:.2f}",
                "ucc": f"{reconciliation.ucc_total:.2f}",
                "difference": f"{reconciliation.difference:.2f}",
            },
        }
    ]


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


def balance_expected(rows: list[ReportRow], end: dt.date) -> dict[str, Decimal]:
    """Row key → the adjustment the one-book lines give a balance-sheet account outside the
    capital assets (sign of its section): tax-only − accounting-only at ``end``."""
    from numo9.ledger import balances
    from numo9.ledger.models import Account, Book

    from .statements import BS_LAYOUT, CAPITAL_ASSETS

    signs = {sub: line.sign for line in _sections(BS_LAYOUT) for sub in line.subtypes}
    accounts = {
        a.code: a
        for a in Account.objects.filter(deleted_at__isnull=True).exclude(subtype__in=CAPITAL_ASSETS)
    }
    ids = [a.pk for a in accounts.values()]
    acc_only = balances.balances(Book.ACCOUNTING, as_of=end, accounts=ids, one_book_only=True)
    tax_only = balances.balances(Book.TAX, as_of=end, accounts=ids, one_book_only=True)
    out: dict[str, Decimal] = {}
    for row in rows:
        code = row.key.removeprefix("account:")
        account = accounts.get(code) if row.key.startswith("account:") else None
        if account is None:
            continue
        diff = tax_only.get(account.pk, ZERO) - acc_only.get(account.pk, ZERO)
        out[row.key] = signs.get(account.subtype, 1) * diff
    return out


def balance_explanations(
    rows: list[ReportRow], income_tax: IncomeTaxOnBalanceSheet
) -> dict[str, list[dict[str, Any]]]:
    """Row key → why its adjustment is there (side by side), by explanation key."""
    capital: set[str] = set()
    inside = False
    for row in rows:
        if row.key == "section:capital_assets":
            inside = True
            continue
        if row.key == "total:capital_assets":
            inside = False
        if inside:
            capital.add(row.key)
    out: dict[str, list[dict[str, Any]]] = {}

    def add(key: str, explain: str, amount: Decimal) -> None:
        if amount != ZERO:
            out.setdefault(key, []).append({"category": explain, "amount": f"{amount:.2f}"})

    for row in rows:
        if row.kind != "row" or len(row.values) != 3:
            continue
        adjustment = row.values[1] or ZERO
        if row.key in capital:
            add(row.key, "capital_assets_at_ucc", adjustment)
        elif row.key == "current_tax_payable":
            add(row.key, "income_tax_payable", adjustment)
        elif row.key == "current_year_earnings":
            add(row.key, "income_tax_current_year", -income_tax.current_year)
            add(row.key, "one_book_entries", adjustment + income_tax.current_year)
        elif row.key == "retained_earnings":
            add(row.key, "income_tax_earlier_years", -income_tax.earlier_years)
            add(row.key, "one_book_entries", adjustment + income_tax.earlier_years)
        else:
            add(row.key, "one_book_entries", adjustment)
    return out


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

    from .feed import loss_carry_forward, tax_line
    from .statements import BS_LAYOUT, TAX_BS

    line = tax_line(organisation, tax_year)
    income_tax = income_tax_on_balance_sheet(organisation, line, start)
    reconciliation = ucc_reconciliation(organisation, tax_year, end)
    tax = balance_figures_for(organisation, Book.TAX, end, income_tax)
    tax.accounts["section:capital_assets"] = []  # at UCC instead (K-08-T06)
    tax.slots["slot:ucc"] = ucc_rows(reconciliation, end)
    rows = balance_totals(render(BS_LAYOUT, tax))
    labels = [pgettext("book", "Tax")]
    problems: list[dict[str, Any]] = []
    explanations: dict[str, list[dict[str, Any]]] = {}
    if view == SIDE_BY_SIDE:
        accounting = balance_figures_for(organisation, Book.ACCOUNTING, end, income_tax)
        rows = side_by_side(balance_totals(render(BS_LAYOUT, accounting)), rows)
        labels = [
            pgettext("book", "Accounting"),
            pgettext("book", "Adjustments"),
            pgettext("book", "Tax"),
        ]
        expected = balance_expected(rows, end)
        problems = assert_reconciled(rows, expected, organisation)
        explanations = balance_explanations(rows, income_tax)
    stale, stale_alerts = stale_block(organisation, line)
    alerts = [
        *problems,
        *stale_alerts,
        *tax_line_alerts(line),
        *ucc_alerts(reconciliation),
        *balance_alerts(rows, labels),
    ]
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
        "ucc_reconciliation": reconciliation.as_dict(),
        "loss_carry_forward": loss_carry_forward(organisation, tax_year).as_dict(),
        "explanations": annotate(explanations),
        "stale": stale,
        "alerts": [*alerts, *loss_alerts(line)],
        "reconciled": not problems,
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
