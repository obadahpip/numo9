"""Tax-purpose income statement and balance sheet (K-08), on the K-01 report engine.

**Layouts (K-08-T02).** Each statement is a fixed sequence of ``LayoutLine`` s — sections that
list accounts by C-01 sub-type, computed lines (net income for tax, the income-tax line, net
income after tax, current income tax payable, capital assets at UCC…) and their totals —
``IS_LAYOUT`` and ``BS_LAYOUT``. ``render(layout, figures, width)`` turns what a builder found
(``Figures``: the value of each computed line and the account rows of each section) into report
rows **in the layout's order**, so every view and export shows the same lines in the same place.
The two statements are registered report definitions (``tax_income_statement``,
``tax_balance_sheet``; category ``tax``, feature ``tax.corporate.read``, permission
``tax.corporate.view``), so K-01 layouts (rename, hide, reorder, text blocks, publish) apply to
them like to any report; ``default_layout(report_id)`` is the K-01 layout configuration of the
standard presentation.

Parameters: ``tax_year`` (the calendar year the tax year ends in — the statements are for a tax
year aligned with the financial year, G-08 ``year_dates``; the tax-statements API requires it, the
generic K-01 runner defaults to the current calendar year) and ``view`` (``tax``, the
default, or ``side_by_side`` — Accounting · Adjustments · Tax).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, pgettext

from numo9.reports.engine import (
    Column,
    ParamSpec,
    ReportDefinition,
    ReportError,
    ReportResult,
    ReportRow,
    register,
)

ZERO = Decimal("0.00")
TAX_IS = "tax_income_statement"
TAX_BS = "tax_balance_sheet"
TAX_VIEW, SIDE_BY_SIDE = "tax", "side_by_side"
VIEWS = (TAX_VIEW, SIDE_BY_SIDE)
BOOKS = ("accounting", "tax")
#: The value columns of the side-by-side view, in order.
SIDE_COLUMNS = ("accounting", "adjustments", "tax")

# ---- layouts (K-08-T02) ---------------------------------------------------------------------


@dataclass(frozen=True)
class LayoutLine:
    """One line of a statement layout.

    ``kind``: ``section`` (a heading; with ``subtypes`` its accounts follow it, signed by
    ``sign`` — 1 shows a debit balance positive, −1 a credit balance), ``total`` (a computed or
    summed figure), ``row`` (a computed figure on its own line) or ``slot`` (rows a builder adds
    there — the UCC classes, the current income tax payable). ``total_of`` names the section a
    ``total`` adds up; ``hide_zero`` leaves a section and its total out when it has no rows and
    its total is 0.00 (the income taxes booked in the tax book are normally none)."""

    key: str
    label: Any
    kind: str
    level: int = 0
    subtypes: tuple[str, ...] = ()
    sign: int = 1
    total_of: str = ""
    hide_zero: bool = False


def _section(key: str, label: Any, subtypes: tuple[str, ...], sign: int, **kw: Any) -> LayoutLine:
    return LayoutLine(f"section:{key}", label, "section", subtypes=subtypes, sign=sign, **kw)


def _total(key: str, label: Any, **kw: Any) -> LayoutLine:
    return LayoutLine(f"total:{key}", label, "total", total_of=f"section:{key}", **kw)


#: Income statement for tax purposes: the tax book's income statement → net income for tax →
#: income tax (G-08) → net income after tax. The booked income taxes sit above net income for
#: tax (the accounting book's provision, added back as Schedule 1 line 101).
IS_LAYOUT: tuple[LayoutLine, ...] = (
    _section("revenue", gettext_lazy("Revenue"), ("revenue",), -1),
    _total("revenue", gettext_lazy("Total revenue")),
    _section("cost_of_sales", gettext_lazy("Cost of sales"), ("cost_of_sales",), 1, hide_zero=True),
    _total("cost_of_sales", gettext_lazy("Total cost of sales"), hide_zero=True),
    LayoutLine("gross_profit", gettext_lazy("Gross profit"), "total"),
    _section(
        "operating_expenses",
        gettext_lazy("Operating expenses"),
        ("operating_expense", "amortisation"),
        1,
    ),
    _total("operating_expenses", gettext_lazy("Total operating expenses")),
    _section("other_income", gettext_lazy("Other income"), ("other_income",), -1, hide_zero=True),
    _total("other_income", gettext_lazy("Total other income"), hide_zero=True),
    _section(
        "other_expenses", gettext_lazy("Other expenses"), ("other_expense",), 1, hide_zero=True
    ),
    _total("other_expenses", gettext_lazy("Total other expenses"), hide_zero=True),
    _section(
        "income_taxes",
        gettext_lazy("Income taxes recorded in the books"),
        ("income_tax",),
        1,
        hide_zero=True,
    ),
    _total(
        "income_taxes", gettext_lazy("Total income taxes recorded in the books"), hide_zero=True
    ),
    LayoutLine("net_income_for_tax", gettext_lazy("Net income for tax"), "total"),
    LayoutLine("income_tax", gettext_lazy("Income tax (computed)"), "total"),
    LayoutLine("net_income_after_tax", gettext_lazy("Net income after tax"), "total"),
)

CURRENT_ASSETS = ("bank", "current_asset", "inventory", "prepayment")
#: Capital assets: presented at UCC in the tax column (K-08-T06).
CAPITAL_ASSETS = ("fixed_asset", "accumulated_amortisation", "intangible")
OTHER_NON_CURRENT = ("non_current_asset",)
CURRENT_LIABILITIES = ("current_liability", "sales_tax_control", "payroll_liability")
LONG_TERM_LIABILITIES = ("non_current_liability",)
EQUITY = ("share_capital", "other_equity", "dividends")

#: Balance sheet for tax purposes, as at the tax year end.
BS_LAYOUT: tuple[LayoutLine, ...] = (
    LayoutLine("section:assets", gettext_lazy("Assets"), "section"),
    _section("current_assets", gettext_lazy("Current assets"), CURRENT_ASSETS, 1, level=1),
    _total("current_assets", gettext_lazy("Total current assets"), level=1),
    _section("capital_assets", gettext_lazy("Capital assets at UCC"), CAPITAL_ASSETS, 1, level=1),
    LayoutLine("slot:ucc", "", "slot", level=1),
    _total("capital_assets", gettext_lazy("Total capital assets"), level=1),
    _section(
        "other_non_current_assets",
        gettext_lazy("Other non-current assets"),
        OTHER_NON_CURRENT,
        1,
        level=1,
        hide_zero=True,
    ),
    _total(
        "other_non_current_assets",
        gettext_lazy("Total other non-current assets"),
        level=1,
        hide_zero=True,
    ),
    LayoutLine("total:assets", gettext_lazy("Total assets"), "total"),
    LayoutLine("section:liabilities", gettext_lazy("Liabilities"), "section"),
    _section(
        "current_liabilities", gettext_lazy("Current liabilities"), CURRENT_LIABILITIES, -1, level=1
    ),
    LayoutLine("current_tax_payable", gettext_lazy("Current income tax payable"), "row", level=2),
    _total("current_liabilities", gettext_lazy("Total current liabilities"), level=1),
    _section(
        "long_term_liabilities",
        gettext_lazy("Long-term liabilities"),
        LONG_TERM_LIABILITIES,
        -1,
        level=1,
        hide_zero=True,
    ),
    _total(
        "long_term_liabilities",
        gettext_lazy("Total long-term liabilities"),
        level=1,
        hide_zero=True,
    ),
    LayoutLine("total:liabilities", gettext_lazy("Total liabilities"), "total"),
    _section("equity", gettext_lazy("Equity"), EQUITY, -1),
    LayoutLine("retained_earnings", gettext_lazy("Retained earnings"), "row", level=1),
    LayoutLine(
        "current_year_earnings", gettext_lazy("Current year earnings after tax"), "row", level=1
    ),
    _total("equity", gettext_lazy("Total equity")),
    LayoutLine(
        "total:liabilities_and_equity", gettext_lazy("Total liabilities and equity"), "total"
    ),
)

LAYOUTS: dict[str, tuple[LayoutLine, ...]] = {TAX_IS: IS_LAYOUT, TAX_BS: BS_LAYOUT}


def layout_of(report_id: str) -> tuple[LayoutLine, ...]:
    try:
        return LAYOUTS[report_id]
    except KeyError:
        raise ReportError(
            f"There's no tax statement {report_id!r}.", code="reports.unknown"
        ) from None


def default_layout(report_id: str) -> dict[str, Any]:
    """The standard presentation as a K-01 layout configuration (``reports.layouts``)."""
    return {
        "rows": [
            {"key": line.key, "label": str(line.label)}
            for line in layout_of(report_id)
            if line.kind != "slot"
        ],
        "text_blocks": [],
    }


@dataclass
class Figures:
    """What a builder found for one book (or the merged view): ``values`` of the computed lines
    by key (one value per column), ``accounts`` — the rows under each section key — and
    ``slots`` — the rows a builder puts at a ``slot`` (or after a computed line, by its key) —
    and ``labels`` that replace a line's label for this run."""

    width: int
    values: dict[str, list[Decimal | None]] = field(default_factory=dict)
    accounts: dict[str, list[ReportRow]] = field(default_factory=dict)
    slots: dict[str, list[ReportRow]] = field(default_factory=dict)
    #: A computed line's label for this run ("Income tax — draft estimate").
    labels: dict[str, str] = field(default_factory=dict)


def _summed(rows: Sequence[ReportRow], width: int) -> list[Decimal | None]:
    return [
        sum((r.values[i] or ZERO for r in rows if i < len(r.values)), ZERO) for i in range(width)
    ]


def render(layout: Sequence[LayoutLine], figures: Figures) -> list[ReportRow]:
    """Report rows in the layout's order (module docstring). A ``total`` with ``total_of`` and no
    value of its own adds up the section's account rows and slot rows."""
    out: list[ReportRow] = []
    width = figures.width
    hidden: set[str] = set()
    for line in layout:
        if line.kind == "section":
            members = [*figures.accounts.get(line.key, [])]
            total_key = "total:" + line.key.split(":", 1)[1] if ":" in line.key else ""
            total = figures.values.get(total_key)
            if (
                line.hide_zero
                and not members
                and not any(figures.slots.get(line.key, []))
                and not any(v for v in (total or []) if v)
            ):
                hidden.add(line.key)
                continue
            out.append(ReportRow(line.key, str(line.label), "section", level=line.level))
            out.extend(members)
            out.extend(figures.slots.get(line.key, []))
            continue
        if line.kind == "slot":
            out.extend(figures.slots.get(line.key, []))
            continue
        if line.total_of and line.total_of in hidden:
            continue
        values = figures.values.get(line.key)
        if values is None and line.total_of:
            section = line.total_of
            members = [r for r in out if r.kind == "row" and _belongs(out, r, section)]
            values = _summed(members, width)
        if values is None:
            if line.kind == "row":
                continue  # a computed row a builder didn't fill (none in this view)
            values = [ZERO] * width
        label = figures.labels.get(line.key) or str(line.label)
        out.append(ReportRow(line.key, label, line.kind, list(values), level=line.level))
        out.extend(figures.slots.get(line.key, []))
    return out


def _belongs(rows: list[ReportRow], row: ReportRow, section: str) -> bool:
    """Whether ``row`` comes after the heading ``section`` and before the next heading or total
    of the same or a higher level."""
    inside = False
    for item in rows:
        if item.key == section:
            inside = True
            level = item.level
            continue
        if inside and item.kind in ("section", "total") and item.level <= level:
            inside = False
        if item is row:
            return inside
    return False


# ---- report definitions ---------------------------------------------------------------------


def check_year(tax_year: Any) -> int:
    year = int(tax_year)
    if not 1900 <= year <= 2999:
        raise ReportError("tax_year is out of range.", code="reports.param.invalid")
    return year


def this_year(organisation: Any) -> int:
    from numo9.assets.cca_report import this_year as cca_this_year

    return cca_this_year(organisation)


def columns_for(view: str, label: str) -> list[Column]:
    if view == SIDE_BY_SIDE:
        return [
            Column("accounting", pgettext("book", "Accounting")),
            Column("adjustments", pgettext("book", "Adjustments")),
            Column("tax", pgettext("book", "Tax")),
        ]
    return [Column("tax", label)]


class _TaxStatement(ReportDefinition):
    category = "tax"
    feature = "tax.corporate.read"
    permission = "tax.corporate.view"
    params = (
        ParamSpec("tax_year", "int"),
        ParamSpec("view", "choice", TAX_VIEW, VIEWS),
    )

    def clean_params(self, raw: Any) -> dict[str, Any]:
        params = super().clean_params(raw)
        if params["tax_year"] is None:
            # The generic runner (K-01) may run it without a year: the organisation's current
            # calendar year, as the CCA schedule (I-03-T22). The tax-statements API requires one.
            from numo9.tenancy.context import current_org

            organisation = current_org()
            params["tax_year"] = (
                this_year(organisation) if organisation is not None else dt.date.today().year
            )
        params["tax_year"] = check_year(params["tax_year"])
        return params

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return columns_for(params["view"], pgettext("book", "Tax"))

    def query(self, organisation: Any, params: dict[str, Any]) -> Any:
        from .statement_builder import build

        return build(organisation, self.id, params["tax_year"], params["view"])

    def rows(self, data: Any, params: dict[str, Any]) -> list[ReportRow]:
        return list(data.rows)

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        return []

    def run_with_extras(self, organisation: Any, raw: Any = None) -> tuple[ReportResult, Any]:
        """The run and the builder's ``TaxStatement`` (its extras: tax line, explanations, UCC
        reconciliation, loss carry-forward, staleness); the alerts are the builder's."""
        from numo9.tenancy.context import org_context

        with org_context(organisation):
            params = self.clean_params(raw)
            data = self.query(organisation, params)
        result = ReportResult(
            self,
            params,
            self.columns(params),
            self.rows(data, params),
            [],
            list(data.extras.get("alerts", [])),
        )
        return result, data

    def run(self, organisation: Any, raw: Any = None) -> ReportResult:
        return self.run_with_extras(organisation, raw)[0]


@register
class TaxIncomeStatementReport(_TaxStatement):
    id = TAX_IS
    slug = "tax-income-statement"
    name = gettext_lazy("Income statement for tax purposes")
    description = gettext_lazy(
        "The tax book's income statement — CCA instead of amortization, non-deductible amounts "
        "removed — with net income for tax, the income tax computed by the corporate tax "
        "computation and net income after tax, alone or beside the accounting book."
    )
    keywords = (
        gettext_lazy("tax income statement"),
        gettext_lazy("net income for tax"),
        gettext_lazy("Schedule 1"),
        "état des résultats fiscal",
    )


@register
class TaxBalanceSheetReport(_TaxStatement):
    id = TAX_BS
    slug = "tax-balance-sheet"
    name = gettext_lazy("Balance sheet for tax purposes")
    description = gettext_lazy(
        "The tax book's balance sheet at the tax year end — capital assets at UCC, current "
        "income tax payable, the loss carry-forward disclosure — alone or beside the accounting "
        "book."
    )
    keywords = (gettext_lazy("tax balance sheet"), gettext_lazy("UCC"), "bilan fiscal")


def _print_on_the_statement_template() -> None:
    """K-08-T13: the PDFs print on the core statements' template (K-02-T14) with their closing
    rows double-ruled."""
    from numo9.reports.exports import STATEMENT_TEMPLATES

    STATEMENT_TEMPLATES[TAX_IS] = frozenset({"net_income_for_tax", "net_income_after_tax"})
    STATEMENT_TEMPLATES[TAX_BS] = frozenset({"total:assets", "total:liabilities_and_equity"})


_print_on_the_statement_template()


def year_label(start: dt.date, end: dt.date) -> str:
    from numo9.documents.formatting import format_date

    return _("%(start)s to %(end)s") % {"start": format_date(start), "end": format_date(end)}


__all__ = [
    "BS_LAYOUT",
    "IS_LAYOUT",
    "SIDE_BY_SIDE",
    "TAX_BS",
    "TAX_IS",
    "TAX_VIEW",
    "Figures",
    "LayoutLine",
    "default_layout",
    "layout_of",
    "render",
]
