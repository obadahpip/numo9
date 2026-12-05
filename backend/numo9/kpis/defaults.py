"""Numo9's starter KPI set (H-13-T05): nine inventory and pricing KPIs with default formulas.

Every formula is registered in the Formula Registry as a **Numo9 default** (platform scope,
approved by the system, "Numo9 default — replace with client formula", ADR-0014 §4) under the
KPI's own key (``kpi.inventory.*``); the client's formula, once received (Agreement 9.1(b),
``docs/analytics/client-kpis.md``), is loaded as a new approved version and wins by resolution —
the tile then loses its "Default formula" badge. Each KPI binds its formula inputs to data sources
of the fixed catalogue (``numo9.kpis.sources``). Seeded by migration ``kpis 0003`` and re-seeded
after every migrate / flush (``KpisConfig.ready`` declares them).

| KPI | Formula | Inputs |
|---|---|---|
| Gross margin % | ``(R - C) / R * 100`` | R revenue, C cogs |
| Contribution margin % | ``(R - V) / R * 100`` | R revenue, V variable_costs |
| GMROI | ``(R - C) / AI`` | AI avg_inventory_value |
| Inventory turnover | ``C / AI`` | (per period, not annualised — as H-10) |
| Days inventory outstanding | ``AI / C * N`` | N days |
| Sell-through % | ``U / (O + RU) * 100`` | U units_sold, O opening_units, RU units_received |
| Stock-out rate % | ``S / T * 100`` | S stockout_days, T stock_days |
| Break-even units | ``F / ((R - V) / U)`` | F fixed_costs (÷ contribution margin per unit) |
| Margin of safety % | ``(R - F * R / (R - V)) / R * 100`` | (revenue − break-even rev.) ÷ revenue |
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_noop

from numo9.formulas.seeding import DefaultFormula

from .registry import INVENTORY, KpiSpec


def _input(name: str, label: str, unit: str) -> dict[str, Any]:
    return {"name": name, "label": label, "unit": unit, "sample": SAMPLES[name]}


#: Sample inputs of the dry run (a plausible quarter of a small retailer).
SAMPLES = {
    "R": "248310", "C": "152960", "V": "171000", "AI": "83000", "N": "92", "U": "4200",
    "O": "3100", "RU": "5600", "S": "620", "T": "10000", "F": "52000",
}  # fmt: skip
LABELS = {
    "R": ("Revenue", "CAD"),
    "C": ("Cost of sales", "CAD"),
    "V": ("Variable costs", "CAD"),
    "AI": ("Average inventory value", "CAD"),
    "N": ("Days in the period", "days"),
    "U": ("Units sold", "units"),
    "O": ("Opening units on hand", "units"),
    "RU": ("Units received", "units"),
    "S": ("Stock-out days", "item-days"),
    "T": ("Item × location days", "item-days"),
    "F": ("Fixed costs", "CAD"),
}
SOURCE_OF = {
    "R": "revenue", "C": "cogs", "V": "variable_costs", "AI": "avg_inventory_value", "N": "days",
    "U": "units_sold", "O": "opening_units", "RU": "units_received", "S": "stockout_days",
    "T": "stock_days", "F": "fixed_costs",
}  # fmt: skip


def _kpi(
    name: str,
    section: str,
    position: int,
    title: str,
    description: str,
    expression: str,
    inputs: tuple[str, ...],
    unit: str,
    decimals: int,
    direction: str,
    output_unit: str,
) -> tuple[DefaultFormula, KpiSpec]:
    key = f"kpi.{INVENTORY}.{name}"
    formula = DefaultFormula(
        key=key,
        name=title,
        description=description,
        expression=expression,
        inputs=[_input(i, *LABELS[i]) for i in inputs],
        output_unit=output_unit,
    )
    spec = KpiSpec(
        key=key,
        group=INVENTORY,
        section=section,
        name=title,
        description=description,
        formula_key=key,
        bindings={i: SOURCE_OF[i] for i in inputs},
        unit=unit,
        decimals=decimals,
        direction=direction,
        position=position,
    )
    return formula, spec


UP, DOWN = "higher_better", "lower_better"

STARTER: tuple[tuple[DefaultFormula, KpiSpec], ...] = (
    _kpi(
        "gross_margin_pct", "profitability", 10, gettext_noop("Gross margin"),
        gettext_noop("Revenue less cost of sales, as a share of revenue."),
        "(R - C) / R * 100", ("R", "C"), "percent", 1, UP, "%",
    ),
    _kpi(
        "contribution_margin_pct", "profitability", 20, gettext_noop("Contribution margin"),
        gettext_noop("Revenue less variable costs, as a share of revenue."),
        "(R - V) / R * 100", ("R", "V"), "percent", 1, UP, "%",
    ),
    _kpi(
        "gmroi", "profitability", 30, gettext_noop("GMROI"),
        gettext_noop("Gross margin return on inventory: gross margin ÷ average inventory value "
                     "at cost."),
        "(R - C) / AI", ("R", "C", "AI"), "ratio", 2, UP, "ratio",
    ),
    _kpi(
        "inventory_turnover", "efficiency", 40, gettext_noop("Inventory turnover"),
        gettext_noop("Cost of sales ÷ average inventory value, for the period (not annualised)."),
        "C / AI", ("C", "AI"), "ratio", 2, UP, "ratio",
    ),
    _kpi(
        "dio", "efficiency", 50, gettext_noop("Days inventory outstanding"),
        gettext_noop("Average inventory value ÷ cost of sales × days in the period."),
        "AI / C * N", ("AI", "C", "N"), "days", 1, DOWN, "days",
    ),
    _kpi(
        "sell_through_pct", "efficiency", 60, gettext_noop("Sell-through"),
        gettext_noop("Units sold ÷ (units on hand at the start + units received), as a "
                     "percentage."),
        "U / (O + RU) * 100", ("U", "O", "RU"), "percent", 1, UP, "%",
    ),
    _kpi(
        "stockout_rate_pct", "risk", 70, gettext_noop("Stock-out rate"),
        gettext_noop("Item × location days with nothing on hand ÷ days counted, as a percentage."),
        "S / T * 100", ("S", "T"), "percent", 1, DOWN, "%",
    ),
    _kpi(
        "break_even_units", "risk", 80, gettext_noop("Break-even units"),
        gettext_noop("Fixed costs ÷ contribution margin per unit sold."),
        "F / ((R - V) / U)", ("F", "R", "V", "U"), "units", 0, DOWN, "units",
    ),
    _kpi(
        "margin_of_safety_pct", "risk", 90, gettext_noop("Margin of safety"),
        gettext_noop("Revenue above break-even revenue, as a share of revenue."),
        "(R - F * R / (R - V)) / R * 100", ("R", "F", "V"), "percent", 1, UP, "%",
    ),
)  # fmt: skip

FORMULAS = tuple(formula for formula, _spec in STARTER)
SPECS = tuple(spec for _formula, spec in STARTER)
