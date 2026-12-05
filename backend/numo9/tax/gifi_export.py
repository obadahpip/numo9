"""Schedule 100 / 125 aggregation from the tax-book trial balance (G-07-T05).

``build(organisation, year_end, whole_dollars=False)`` → ``GifiExport``: the GIFI lines of the
year ending ``year_end``, generated from the **tax book** (``gifi_figures.figures``: the
pre-closing tax-book trial balance — balance-sheet accounts on the date, revenue and expense over
the fiscal year) and the account mappings in force on ``year_end`` (``gifi_mapping.resolve``).

**Item lines** — per GIFI code, Σ of the figures of the accounts mapped to it (an account without
a valid mapping is an export blocker, ``gifi_mapping.blockers``, and is left out until mapped).
The amount reported is the raw ``debit − credit`` × the code's ``sign`` (G-07-T01): debit-normal
lines (assets, expenses) positive for a debit balance, credit-normal lines (liabilities, equity,
revenue) positive for a credit balance; a contra account (accumulated amortization, allowance)
comes out negative.

**Computed lines** (never mapped; ``GifiCode.is_summary``) — sums of the item lines over the CRA
ranges, computed on raw amounts and reported with the total's own sign:

- Schedule 100: 1599 current assets (1000–1598); 2008 / 2009 tangible capital assets and their
  accumulated amortization (1600–2007, the "Accumulated …" codes in 2009); 2178 / 2179 the same
  for intangibles (2010–2177); 2589 long-term assets (2180–2588); **2599 total assets** = 1599 +
  2008 + 2009 + 2178 + 2179 + 2589; 3139 current liabilities (2600–3138); 3450 long-term
  liabilities (3140–3449); **3499 total liabilities** = 3139 + 3450;
- retained earnings: **3660** start = the accounts mapped to 3600 (the Retained earnings and
  Current-year earnings accounts: their pre-closing balance) + revenue and expense of earlier
  years never rolled (``prior_pl``); **3680** net income = the year's income (9999, plus 9998
  other comprehensive income when there is any — Numo9 has no accumulated-OCI equity line);
  3700–3745 as mapped (dividends reduce); **3849** end = 3660 + 3680 + the 3700–3848 lines; the
  balance-sheet line **3600** reports 3849;
- **3620 total shareholder equity** = the equity lines 3500–3599 with 3600 = 3849 (partners'
  capital lines included if any are mapped); **3640** = 3499 + 3620;
- Schedule 125: 8089 sales of goods and services (8000–8088); **8299 total revenue**
  (8000–8298); 8518 cost of sales (8300–8517); 8519 gross profit (8299 − 8518); 9367 operating
  expenses (8520–9366); **9368 total expenses** = 8518 + 9367; 9369 net non-farming income;
  9659 / 9898 / 9899 farming revenue, expenses and net income (when farming lines exist); 9970 net
  income before taxes and extraordinary items; **9999** net income after taxes and extraordinary
  items (9975–9995 deducted); 9998 other comprehensive income (7000–7020, when any).

Because the tax book balances, **2599 = 3640** whenever nothing is blocked (``checks``).

``whole_dollars`` (the GIFI flat file, which takes dollars only): every item line is rounded half
away from zero to the dollar first, totals are recomputed from the rounded lines, and the
rounding difference between the two sides of the balance sheet (at most a few dollars) is added
to line 3740 Other items affecting retained earnings and reported as ``rounding``.

The **tie-out** (``tie_out``) compares the export with the K-07 tax-book trial balance on the same
date: total assets, total liabilities, equity incl. the year's earnings and the year's net income;
every difference must be 0.00.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from numo9.ledger.models import AccountType, GifiCode
from numo9.tenancy.models import Organisation

from .gifi_figures import INCOME_TYPES, Figures, figures, tax_trial_balance
from .gifi_mapping import Blocker, blockers, resolve

ZERO = Decimal("0.00")
DOLLAR = Decimal("1")
RE_CODE = "3600"
ROUNDING_CODE = "3740"
BALANCE_SHEET_ASSET_LIABILITY = frozenset({AccountType.ASSET, AccountType.LIABILITY})


@dataclass(frozen=True)
class LineAccount:
    account_id: int
    public_id: str
    code: str
    name: str
    amount: Decimal  # raw debit − credit in the tax book


@dataclass(frozen=True)
class GifiLine:
    code: str
    description: str
    schedule: int
    sign: int
    raw: Decimal  # debit − credit
    is_total: bool
    accounts: tuple[LineAccount, ...] = ()

    @property
    def amount(self) -> Decimal:
        """The amount reported: raw × sign (a credit-normal line shows its credit balance)."""
        return self.raw * self.sign


@dataclass(frozen=True)
class TieOutRow:
    key: str
    label: str
    tax_book: Decimal
    export: Decimal

    @property
    def difference(self) -> Decimal:
        return self.tax_book - self.export


@dataclass
class GifiExport:
    organisation: Organisation
    start: dt.date
    end: dt.date
    whole_dollars: bool
    lines: dict[str, GifiLine] = field(default_factory=dict)
    blockers: list[Blocker] = field(default_factory=list)
    tie_out: list[TieOutRow] = field(default_factory=list)
    rounding: Decimal = ZERO
    tax_trial_balance: Any = None

    def schedule(self, number: int) -> list[GifiLine]:
        return [line for code, line in sorted(self.lines.items()) if line.schedule == number]

    def amount(self, code: str) -> Decimal:
        line = self.lines.get(code)
        return ZERO if line is None else line.amount

    @property
    def balanced(self) -> bool:
        return self.amount("2599") == self.amount("3640")

    @property
    def ties_out(self) -> bool:
        return all(row.difference == ZERO for row in self.tie_out)

    @property
    def ready(self) -> bool:
        """Nothing blocks the export, the balance sheet balances and every tie-out is 0."""
        return not self.blockers and self.balanced and self.ties_out

    @property
    def checks(self) -> dict[str, bool]:
        return {
            "no_blockers": not self.blockers,
            "balance_sheet_balances": self.balanced,
            "ties_to_tax_book": self.ties_out,
        }


def _in(code: str, first: int, last: int) -> bool:
    return first <= int(code) <= last


def _accumulated(gifi: GifiCode) -> bool:
    return gifi.description.lower().startswith("accumulated")


def _round(value: Decimal) -> Decimal:
    return value.quantize(DOLLAR, rounding=ROUND_HALF_UP).quantize(Decimal("0.01"))


def _sum(raw: dict[str, Decimal], codes: Iterable[str]) -> Decimal:
    return sum((raw[code] for code in codes), ZERO)


def build(
    organisation: Organisation, year_end: dt.date, *, whole_dollars: bool = False
) -> GifiExport:
    """The Schedule 100 / 125 lines of the year ending ``year_end`` (module docstring)."""
    data = figures(organisation, year_end)
    resolved = resolve(organisation, year_end)
    blocked = blockers(organisation, year_end)
    blocked_ids = {item.account.pk for item in blocked}
    codes = {row.code: row for row in GifiCode.objects.all()}

    raw: dict[str, Decimal] = {}
    members: dict[str, list[LineAccount]] = {}
    for account_id, amount in sorted(
        data.amounts.items(), key=lambda kv: data.accounts[kv[0]].code.casefold()
    ):
        code = resolved[account_id].code
        if account_id in blocked_ids or code is None:  # an unmapped account is a blocker
            continue
        account = data.accounts[account_id]
        raw[code] = raw.get(code, ZERO) + amount
        members.setdefault(code, []).append(
            LineAccount(account.pk, str(account.public_id), account.code, account.name, amount)
        )

    exact = _lines(raw, data.prior_pl, codes, members)
    export = GifiExport(organisation, data.start, data.end, whole_dollars, exact, blocked)
    export.tax_trial_balance = tax_trial_balance(organisation, data.end)
    export.tie_out = _tie_out(data, export)  # always on the exact (cents) lines
    if whole_dollars:
        rounded = {code: _round(value) for code, value in raw.items()}
        prior_pl = _round(data.prior_pl)
        imbalance = sum(rounded.values(), ZERO) + prior_pl
        if imbalance:
            export.rounding = imbalance  # as reported on 3740 (a credit-normal line)
            rounded[ROUNDING_CODE] = rounded.get(ROUNDING_CODE, ZERO) - imbalance
        export.lines = _lines(rounded, prior_pl, codes, members)
    return export


def _lines(
    raw: dict[str, Decimal],
    prior_pl: Decimal,
    codes: dict[str, GifiCode],
    members: dict[str, list[LineAccount]],
) -> dict[str, GifiLine]:
    """Item lines from ``raw`` (code → debit − credit) and the computed lines."""
    items = {code: value for code, value in raw.items() if not codes[code].is_summary}
    lines: dict[str, GifiLine] = {}

    def line(code: str, value: Decimal, accounts: Iterable[LineAccount] = ()) -> None:
        gifi = codes[code]
        lines[code] = GifiLine(
            code,
            gifi.description,
            gifi.schedule,
            gifi.sign,
            value,
            gifi.is_summary,
            tuple(accounts),
        )

    for code, value in items.items():
        line(code, value, members.get(code, ()))

    def range_total(first: int, last: int, where: Any = None) -> tuple[Decimal, bool]:
        chosen = [
            code
            for code in items
            if _in(code, first, last) and (where is None or where(codes[code]))
        ]
        return _sum(items, chosen), bool(chosen)

    def total(code: str, value: Decimal, present: bool = True) -> None:
        if present:
            line(code, value)

    # ---- Schedule 125 ---------------------------------------------------------------------------
    sales, has_sales = range_total(8000, 8088)
    revenue, _r = range_total(8000, 8298)
    cost, has_cost = range_total(8300, 8517)
    operating, _o = range_total(8520, 9366)
    farm_revenue, has_farm_revenue = range_total(9370, 9658)
    farm_expenses, has_farm_expenses = range_total(9660, 9897)
    after, _a = range_total(9900, 9997)
    oci, has_oci = range_total(7000, 7020)
    has_farm = has_farm_revenue or has_farm_expenses
    total("8089", sales, has_sales)
    total("8299", revenue)
    total("8518", cost, has_cost)
    total("8519", revenue + cost, has_cost)
    total("9367", operating)
    total("9368", cost + operating)
    total("9369", revenue + cost + operating)
    total("9659", farm_revenue, has_farm)
    total("9898", farm_expenses, has_farm)
    total("9899", farm_revenue + farm_expenses, has_farm)
    before_tax = revenue + cost + operating + farm_revenue + farm_expenses
    total("9970", before_tax)
    total("9998", oci, has_oci)
    net_income = before_tax + after  # raw: negative = a profit
    total("9999", net_income)

    # ---- Schedule 100 ---------------------------------------------------------------------------
    current, _c = range_total(1000, 1598)
    tangible, has_tangible = range_total(1600, 2007, lambda g: not _accumulated(g))
    tangible_am, has_tangible_am = range_total(1600, 2007, _accumulated)
    intangible, has_intangible = range_total(2010, 2177, lambda g: not _accumulated(g))
    intangible_am, has_intangible_am = range_total(2010, 2177, _accumulated)
    long_term, has_long_term = range_total(2180, 2588)
    total("1599", current)
    total("2008", tangible, has_tangible or has_tangible_am)
    total("2009", tangible_am, has_tangible or has_tangible_am)
    total("2178", intangible, has_intangible or has_intangible_am)
    total("2179", intangible_am, has_intangible or has_intangible_am)
    total("2589", long_term, has_long_term)
    total("2599", current + tangible + tangible_am + intangible + intangible_am + long_term)
    current_liabilities, _cl = range_total(2600, 3138)
    long_term_liabilities, _ll = range_total(3140, 3449)
    total("3139", current_liabilities)
    total("3450", long_term_liabilities)
    liabilities = current_liabilities + long_term_liabilities
    total("3499", liabilities)

    re_start = items.get(RE_CODE, ZERO) + prior_pl
    year_income = net_income + oci
    re_items, _ri = range_total(3700, 3848)
    re_end = re_start + year_income + re_items
    line("3660", re_start)
    line("3680", year_income)
    line("3849", re_end)
    line(RE_CODE, re_end, members.get(RE_CODE, ()))
    other_equity, _oe = range_total(3500, 3599, lambda g: g.code != RE_CODE)
    equity = other_equity + re_end
    total("3620", equity)
    total("3640", liabilities + equity)
    return lines


def _tie_out(data: Figures, export: GifiExport) -> list[TieOutRow]:
    """The export against the K-07 tax-book trial balance on the same date."""
    from django.utils.translation import gettext as _

    by_type: dict[str, Decimal] = {}
    for row in export.tax_trial_balance.rows:
        by_type[row.type] = by_type.get(row.type, ZERO) + row.balance
    assets = by_type.get(AccountType.ASSET, ZERO)
    liabilities = -by_type.get(AccountType.LIABILITY, ZERO)
    # Equity incl. earnings: the equity accounts + whatever revenue and expense accounts still
    # hold (all the year's income while the year is open, nothing once it is rolled).
    equity = -sum(
        (value for kind, value in by_type.items() if kind not in BALANCE_SHEET_ASSET_LIABILITY),
        ZERO,
    )
    net_income = -sum(
        (value for pk, value in data.amounts.items() if data.accounts[pk].type in INCOME_TYPES),
        ZERO,
    )
    return [
        TieOutRow("assets", _("Total assets (2599)"), assets, export.amount("2599")),
        TieOutRow("liabilities", _("Total liabilities (3499)"), liabilities, export.amount("3499")),
        TieOutRow(
            "equity",
            _("Shareholder equity incl. the year's earnings (3620)"),
            equity,
            export.amount("3620"),
        ),
        TieOutRow(
            "net_income",
            _("Net income incl. other comprehensive income (3680)"),
            net_income,
            export.amount("3680"),
        ),
    ]
