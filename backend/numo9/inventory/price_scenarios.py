"""Price scenarios: creation and the projection engine (H-12-T06; guide
``docs/user-guide/pricing.md``). Projections are **estimates**: they never change a price — only
applying a scenario does (``numo9.inventory.pricing_apply``).

**Per line** (``project_line`` — pure, no database; the figures a spreadsheet reproduces, see
``tests/fixtures/inventory/pricing/scenarios.yaml``):

1. **current price** P0 — the line's price from the scenario's price list (the quantity-1 price in
   force on the projection day), else the item's base sales price (lists in the base currency only);
   without either, the baseline's average realised price (revenue ÷ units) when there were sales;
2. **new price** P1 — ``pct``: P0 × (1 + v ÷ 100); ``amount``: P0 + v; ``target_price``: v;
   ``target_margin``: c ÷ (1 − v ÷ 100), c the landed unit cost (gross margin on cost); never below
   0, then **rounded** (``round_price``): to the cent, ending in .99 / .95 (the nearest such
   price, ties up, at least 0.99 / 0.95 for a price above 0), to the nickel or to the whole dollar
   (half up);
3. **units** — the baseline's net units U0 (or the line's **expected units** when the item had no
   sales; none → 0 and flagged ``no_baseline``); with elasticity e (% volume change per 1 % price
   change) U1 = U0 × (1 + e × Δ% ÷ 100), Δ% = (P1 − P0) ÷ P0 × 100 (0 when P0 is 0), rounded to 4
   decimals; below 0 → **0 and flagged** ``units_floored``. Elasticity 0 ⇒ units unchanged;
4. **revenue** R1 — the baseline revenue scaled by the price and volume ratios,
   R0 × (P1 ÷ P0) × (U1 ÷ U0), so a scenario that changes nothing projects exactly the baseline
   (the realised discounts and price-list mix stay as they were; the ratios also make it neutral to
   the list's currency); without baseline sales (or P0 = 0) R1 = P1 × U1;
5. **COGS** = unit COGS × U1 — the baseline's average unit COGS (C0 ÷ U0), else the landed unit
   cost (``landed_unit_costs``: the costing's value ÷ quantity on hand, landed costs included);
6. **variable costs** — the organisation's variable cost rules in force on the projection day
   (``margins.RuleBook``: item › nearest category › organisation per kind) on U1, R1 and COGS1,
   each kind rounded to the cent;
7. **CM** = ``inventory.contribution_margin(R1, COGS1, V1)`` (Formula Registry); the baseline CM is
   the margin service's figure for the item over the baseline period (``margins.margins``).

Profit impact = Δ CM: fixed costs are excluded and don't move with prices. Money is rounded half
up to the cent; prices are stored with four decimals.

**Per scenario** (``project_scenario``): every line projected, ``warnings`` set by the guard rails
(``numo9.inventory.pricing_guards``: below landed cost, below the minimum margin…), the totals
cached on the scenario (baseline and projected units, revenue, COGS, variable costs, CM, Δ CM and
Δ CM %, warnings count) with ``projected_on``.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal
from typing import Any

from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext as _

from numo9.formulas import services as formulas

from .margins import KINDS, MarginQuery, RuleBook, margins, money
from .models import InventoryError
from .pricing_formulas import CM_KEY
from .pricing_models import (
    HUNDRED,
    MAX_SCENARIO_LINES,
    ChangeType,
    PriceScenario,
    PriceScenarioLine,
    Rounding,
    ScenarioSource,
    ScenarioStatus,
)

ZERO = Decimal(0)
CENT = Decimal("0.01")
FOUR = Decimal("0.0001")
ONE = Decimal(1)
#: Default baseline: the last 90 days.
BASELINE_DAYS = 90


def _refuse(field: str, message: str, code: str) -> InventoryError:
    return InventoryError.on(field, message, code)


# ---- the pure engine ------------------------------------------------------------------------


def round_price(price: Decimal, rule: str) -> Decimal:
    """``price`` (≥ 0) rounded by ``rule`` (module docstring, step 2)."""
    price = max(ZERO, Decimal(price))
    if rule in (Rounding.END_99, Rounding.END_95):
        if price == 0:
            return ZERO.quantize(CENT)
        ending = Decimal("0.99") if rule == Rounding.END_99 else Decimal("0.95")
        whole = price.to_integral_value(rounding=ROUND_FLOOR)
        candidates = [c for c in (whole - 1 + ending, whole + ending) if c > 0]
        best = min(candidates, key=lambda c: (abs(c - price), -c))
        return best.quantize(CENT)
    if rule == Rounding.NICKEL:
        return (
            (price / Decimal("0.05")).quantize(ONE, rounding=ROUND_HALF_UP) * Decimal("0.05")
        ).quantize(CENT)
    if rule == Rounding.WHOLE:
        rounded = price.quantize(ONE, rounding=ROUND_HALF_UP)
        if rounded == 0 and price > 0:
            rounded = ONE
        return rounded.quantize(CENT)
    return price.quantize(CENT, rounding=ROUND_HALF_UP)


def new_price(
    current: Decimal | None, change_type: str, value: Decimal, unit_cost: Decimal | None
) -> Decimal | None:
    """The unrounded new price (step 2); None when it can't be worked out (no current price for a
    relative change, no cost for a target margin)."""
    value = Decimal(value)
    if change_type == ChangeType.TARGET_PRICE:
        return max(ZERO, value)
    if change_type == ChangeType.TARGET_MARGIN:
        if unit_cost is None or value >= HUNDRED:
            return None
        return max(ZERO, Decimal(unit_cost) / (ONE - value / HUNDRED))
    if current is None:
        return None
    if change_type == ChangeType.AMOUNT:
        return max(ZERO, current + value)
    return max(ZERO, current * (ONE + value / HUNDRED))


def project_units(
    base_units: Decimal, current: Decimal | None, price: Decimal, elasticity: Decimal
) -> tuple[Decimal, bool]:
    """Units after the price change (step 3): ``(units, floored)``."""
    if elasticity == 0 or not current:
        return Decimal(base_units).quantize(FOUR, rounding=ROUND_HALF_UP), False
    change_pct = (price - current) / current * HUNDRED
    units = Decimal(base_units) * (ONE + Decimal(elasticity) * change_pct / HUNDRED)
    if units < 0:
        return ZERO.quantize(FOUR), True
    return units.quantize(FOUR, rounding=ROUND_HALF_UP), False


@dataclass(frozen=True)
class LineInput:
    item_id: int
    current_price: Decimal | None
    change_type: str = ChangeType.PERCENT
    change_value: Decimal = ZERO
    elasticity: Decimal = ZERO
    rounding: str = Rounding.NONE
    expected_units: Decimal | None = None
    baseline_units: Decimal = ZERO
    baseline_revenue: Decimal = ZERO
    baseline_cogs: Decimal = ZERO
    unit_cost: Decimal | None = None


@dataclass
class Projection:
    current_price: Decimal | None
    price: Decimal | None
    units: Decimal = ZERO
    revenue: Decimal = ZERO
    cogs: Decimal = ZERO
    costs: dict[str, Decimal] = field(default_factory=dict)
    variable_costs: Decimal = ZERO
    cm: Decimal = ZERO
    flags: set[str] = field(default_factory=set)


#: Variable costs of (units, revenue, cogs) → {kind: cost}.
CostFn = Callable[[Decimal, Decimal, Decimal], dict[str, Decimal]]
#: Contribution margin of (revenue, cogs, variable costs).
CmFn = Callable[[Decimal, Decimal, Decimal], Decimal]


def _plain_cm(revenue: Decimal, cogs: Decimal, costs: Decimal) -> Decimal:
    return revenue - cogs - costs


def project_line(line: LineInput, costs: CostFn, cm: CmFn = _plain_cm) -> Projection:
    """One line's projection (module docstring, steps 1–7)."""
    base_units = Decimal(line.baseline_units)
    had_sales = base_units > 0
    current = line.current_price
    if current is None and had_sales:
        current = money(Decimal(line.baseline_revenue) / base_units)
    raw = new_price(current, line.change_type, line.change_value, line.unit_cost)
    if raw is None:
        flag = "no_cost" if line.change_type == ChangeType.TARGET_MARGIN else "no_price"
        return Projection(current, None, flags={flag})
    price = round_price(raw, line.rounding)
    out = Projection(current, price)
    if had_sales:
        start = base_units
    elif line.expected_units is not None:
        start = Decimal(line.expected_units)
        out.flags.add("manual_units")
    else:
        start = ZERO
        out.flags.add("no_baseline")
    out.units, floored = project_units(start, current, price, Decimal(line.elasticity))
    if floored:
        out.flags.add("units_floored")
    if had_sales and current:
        out.revenue = money(
            Decimal(line.baseline_revenue) * (price / current) * (out.units / base_units)
        )
    else:
        out.revenue = money(price * out.units)
    if had_sales:
        unit_cogs = Decimal(line.baseline_cogs) / base_units
    else:
        unit_cogs = Decimal(line.unit_cost) if line.unit_cost is not None else ZERO
    out.cogs = money(unit_cogs * out.units)
    out.costs = {k: money(v) for k, v in costs(out.units, out.revenue, out.cogs).items()}
    out.variable_costs = sum(out.costs.values(), ZERO)
    out.cm = money(cm(out.revenue, out.cogs, out.variable_costs))
    return out


# ---- reading the books ----------------------------------------------------------------------


def landed_unit_costs(organisation: Any, item_ids: Iterable[int]) -> dict[int, Decimal]:
    """Each item's current unit cost from the costing (``ItemCost``: Σ value ÷ Σ quantity on hand
    over its scopes — landed costs are in the value — else the highest last known cost)."""
    from numo9.tenancy.context import org_context

    from .models import ItemCost

    totals: dict[int, list[Decimal]] = {}
    with org_context(organisation):
        rows = ItemCost._base_manager.filter(
            organisation_id=organisation.pk, item_id__in=list(item_ids)
        ).values_list("item_id", "quantity", "value", "last_cost", "avg_cost")
        for item_id, qty, value, last, avg in rows:
            entry = totals.setdefault(item_id, [ZERO, ZERO, ZERO])
            if qty > 0:
                entry[0] += qty
                entry[1] += value
            entry[2] = max(entry[2], last or ZERO, avg or ZERO)
    out: dict[int, Decimal] = {}
    for item_id, (qty, value, last) in totals.items():
        if qty > 0:
            out[item_id] = (value / qty).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
        elif last > 0:
            out[item_id] = last
    return out


def current_prices(
    organisation: Any, price_list: Any, items: Sequence[Any], on: dt.date
) -> dict[int, Decimal | None]:
    """The quantity-1 price of each item on ``on`` in ``price_list``, else the item's base sales
    price when the list is in the base currency (or there's no list)."""
    from numo9.items.models import PriceListItem
    from numo9.orgsettings.models import BASE_CURRENCY

    found: dict[int, Decimal] = {}
    if price_list is not None:
        entries = PriceListItem._base_manager.filter(
            price_list_id=price_list.pk,
            item_id__in=[i.pk for i in items],
            min_qty=ONE,
            deleted_at__isnull=True,
        ).filter(
            (Q(valid_from__isnull=True) | Q(valid_from__lte=on))
            & (Q(valid_to__isnull=True) | Q(valid_to__gte=on))
        )
        found = {e.item_id: e.price for e in entries}
    base_ok = price_list is None or price_list.currency == BASE_CURRENCY
    return {i.pk: found.get(i.pk, i.sales_price if base_ok else None) for i in items}


# ---- creating and projecting ----------------------------------------------------------------


def default_baseline(today: dt.date) -> tuple[dt.date, dt.date]:
    end = today - dt.timedelta(days=1)
    return end - dt.timedelta(days=BASELINE_DAYS - 1), end


def default_price_list(organisation: Any) -> Any:
    from numo9.items.models import PriceList

    return PriceList._base_manager.filter(
        organisation_id=organisation.pk, is_default=True, deleted_at__isnull=True
    ).first()


def items_of_category(organisation: Any, category: Any) -> list[int]:
    from numo9.items.models import Item, ItemCategory

    roots = ItemCategory._base_manager.filter(
        organisation_id=organisation.pk, path__startswith=category.path, deleted_at__isnull=True
    ).values_list("pk", flat=True)
    return list(
        Item._base_manager.filter(
            organisation_id=organisation.pk,
            category_id__in=list(roots),
            deleted_at__isnull=True,
            status="active",
        )
        .order_by("code")
        .values_list("pk", flat=True)
    )


@transaction.atomic
def create_scenario(
    organisation: Any,
    *,
    name: str,
    item_ids: Sequence[int],
    user: Any = None,
    baseline: tuple[dt.date, dt.date] | None = None,
    price_list: Any = "default",
    change_type: str = ChangeType.PERCENT,
    change_value: Decimal = ZERO,
    elasticity: Decimal = ZERO,
    rounding: str = Rounding.NONE,
    source: str = ScenarioSource.MANUAL,
    today: dt.date | None = None,
) -> PriceScenario:
    """A draft scenario with one line per item (duplicates dropped), projected."""
    from numo9.contacts.models import organisation_today

    day = today or organisation_today(organisation)
    wanted = list(dict.fromkeys(int(i) for i in item_ids))
    if not wanted:
        raise _refuse("items", _("Choose at least one item."), "inventory.scenario.no_items")
    if len(wanted) > MAX_SCENARIO_LINES:
        raise _refuse(
            "items",
            _("A scenario holds at most %(max)s items.") % {"max": MAX_SCENARIO_LINES},
            "inventory.scenario.too_many_items",
        )
    start, end = baseline or default_baseline(day)
    chosen_list = default_price_list(organisation) if price_list == "default" else price_list
    scenario = PriceScenario(
        organisation=organisation,
        name=name,
        source=source,
        baseline_from=start,
        baseline_to=end,
        price_list=chosen_list,
        created_by=user,
    )
    scenario.save()
    add_items(scenario, wanted, change_type, change_value, elasticity, rounding, today=day)
    return project_scenario(scenario, on=day)


def add_items(
    scenario: PriceScenario,
    item_ids: Sequence[int],
    change_type: str = ChangeType.PERCENT,
    change_value: Decimal = ZERO,
    elasticity: Decimal = ZERO,
    rounding: str = Rounding.NONE,
    *,
    today: dt.date | None = None,
) -> list[PriceScenarioLine]:
    """Lines for the items not yet in the scenario, with their current price (not projected)."""
    from numo9.contacts.models import organisation_today
    from numo9.items.models import Item

    organisation = scenario.organisation
    day = today or organisation_today(organisation)
    present = set(scenario.lines.values_list("item_id", flat=True))
    items = list(
        Item._base_manager.filter(
            organisation_id=organisation.pk, pk__in=item_ids, deleted_at__isnull=True
        )
    )
    if len(items) != len(set(item_ids)):
        raise _refuse("items", _("Nothing found for one of the items."), "inventory.scenario.item")
    if len(present) + len(items) > MAX_SCENARIO_LINES:
        raise _refuse(
            "items",
            _("A scenario holds at most %(max)s items.") % {"max": MAX_SCENARIO_LINES},
            "inventory.scenario.too_many_items",
        )
    prices = current_prices(organisation, scenario.price_list, items, day)
    made = []
    for item in sorted(items, key=lambda i: i.code):
        if item.pk in present:
            continue
        line = PriceScenarioLine(
            organisation=organisation,
            scenario=scenario,
            item=item,
            current_price=prices.get(item.pk),
            change_type=change_type,
            change_value=change_value,
            elasticity=elasticity,
            rounding=rounding,
        )
        line.clean()
        made.append(line)
    PriceScenarioLine.objects.bulk_create(made, batch_size=500)
    return made


def _cm_fn(organisation: Any, on: dt.date) -> CmFn:
    formula = formulas.require(CM_KEY, organisation=organisation, on=on)

    def cm(revenue: Decimal, cogs: Decimal, costs: Decimal) -> Decimal:
        return formulas.evaluate_version(formula, {"R": revenue, "C": cogs, "V": costs}).value

    return cm


def _totals(lines: Sequence[PriceScenarioLine]) -> dict[str, Any]:
    def total(attr: str) -> Decimal:
        return sum((Decimal(getattr(line, attr)) for line in lines), ZERO)

    out: dict[str, Any] = {}
    for side in ("baseline", "projected"):
        out[side] = {
            "units": f"{total(f'{side}_units').normalize():f}",
            "revenue": f"{money(total(f'{side}_revenue')):.2f}",
            "cogs": f"{money(total(f'{side}_cogs')):.2f}",
            "variable_costs": f"{money(total(f'{side}_variable_costs')):.2f}",
            "cm": f"{money(total(f'{side}_cm')):.2f}",
        }
    base_cm, new_cm = total("baseline_cm"), total("projected_cm")
    out["delta_cm"] = f"{money(new_cm - base_cm):.2f}"
    change = (new_cm - base_cm) / abs(base_cm) * HUNDRED if base_cm else None
    out["delta_cm_pct"] = (
        f"{change.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)}" if change is not None else None
    )
    out["lines"] = len(lines)
    out["warnings"] = sum(len(line.warnings or []) for line in lines)
    return out


PROJECTED_FIELDS = (
    "current_price", "baseline_units", "baseline_revenue", "baseline_cogs",
    "baseline_variable_costs", "baseline_cm", "unit_cost", "projected_price", "projected_units",
    "projected_revenue", "projected_cogs", "projected_variable_costs", "projected_cm", "warnings",
)  # fmt: skip


def project_scenario(scenario: PriceScenario, *, on: dt.date | None = None) -> PriceScenario:
    """Project every line (module docstring) and cache the totals; returns the scenario."""
    from numo9.tenancy.context import org_context

    with org_context(scenario.organisation), transaction.atomic():
        return _project(scenario, on)


def _project(scenario: PriceScenario, on: dt.date | None) -> PriceScenario:
    from numo9.contacts.models import organisation_today

    from .pricing_guards import check_line, min_margin

    organisation = scenario.organisation
    day = on or organisation_today(organisation)
    lines = list(scenario.lines.select_related("item").order_by("id"))
    item_ids = [line.item_id for line in lines]
    baseline = (
        {
            row.key: row
            for row in margins(
                organisation,
                MarginQuery(scenario.baseline_from, scenario.baseline_to, item_ids=tuple(item_ids)),
            ).rows
        }
        if item_ids
        else {}
    )
    costs = landed_unit_costs(organisation, item_ids)
    book = RuleBook(organisation, date_from=day, date_to=day)
    book.load_items(item_ids)
    cm = _cm_fn(organisation, day)
    floor_pct = min_margin(organisation)
    refreshed = current_prices(
        organisation, scenario.price_list, [line.item for line in lines], day
    )
    for line in lines:
        base = baseline.get(line.item_id)
        line.current_price = refreshed.get(line.item_id)
        line.baseline_units = base.units if base else ZERO
        line.baseline_revenue = base.revenue if base else ZERO
        line.baseline_cogs = base.cogs if base else ZERO
        line.baseline_variable_costs = base.variable_costs if base else ZERO
        line.baseline_cm = base.cm if base else ZERO
        line.unit_cost = costs.get(line.item_id)
        item_id = line.item_id

        def rule_costs(
            units: Decimal, revenue: Decimal, cogs: Decimal, item_id: int = item_id
        ) -> dict[str, Decimal]:
            return book.costs(item_id, day, units, revenue, cogs)

        result = project_line(
            LineInput(
                item_id=line.item_id,
                current_price=line.current_price,
                change_type=line.change_type,
                change_value=line.change_value,
                elasticity=line.elasticity,
                rounding=line.rounding,
                expected_units=line.expected_units,
                baseline_units=line.baseline_units,
                baseline_revenue=line.baseline_revenue,
                baseline_cogs=line.baseline_cogs,
                unit_cost=line.unit_cost,
            ),
            rule_costs,
            cm,
        )
        if line.current_price is None and result.current_price is not None:
            line.current_price = result.current_price
        line.projected_price = result.price
        line.projected_units = result.units
        line.projected_revenue = result.revenue
        line.projected_cogs = result.cogs
        line.projected_variable_costs = result.variable_costs
        line.projected_cm = result.cm
        line.warnings = check_line(line, result, floor_pct, item=line.item)
    PriceScenarioLine.objects.bulk_update(lines, PROJECTED_FIELDS, batch_size=500)
    scenario.totals = _totals(lines)
    scenario.projected_on = day
    scenario.save(update_fields=["totals", "projected_on", "updated_at"])
    return scenario


def require_draft(scenario: PriceScenario) -> None:
    if scenario.status != ScenarioStatus.DRAFT:
        raise InventoryError.on(
            "status",
            _("This scenario is %(status)s: only a draft can change.")
            % {"status": scenario.get_status_display().lower()},
            "inventory.scenario.not_draft",
        )


__all__ = ["KINDS", "LineInput", "Projection", "project_line", "project_scenario", "round_price"]
