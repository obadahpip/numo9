"""EOQ parameter derivation (H-11-T08): the inputs the EOQ engine reads, from history and links.

``derive(organisation, item, location=None, params=None, as_at=None)`` → ``Derived``:

- **D** (annual demand) = H-10 **velocity × 365** over the organisation's ``derive_window`` (90 /
  180 / 365 days, ``EoqSettings``) ending on ``as_at`` (default: the organisation's today), 4 dp
  half up; **σ_d** = the H-10 σ of daily demand (sample standard deviation, net of returns).
  For one location: that item × location pair; for every location (``location`` None): Σ of the
  pairs' velocities and σ = √(Σ σ²) (locations' daily demands taken as independent — documented
  assumption). No sales in the window: D = 0 and σ = 0 (the engine then explains "no demand").
  ``days`` is the counted history (fewer than the window for a new item: ``insufficient``).
- **L** (lead time, days): the parameters' own ``lead_time_days``, else the **preferred
  supplier's** ``lead_time_days`` (H-01-T05), else the organisation default — flagged
  ``lead_time_source = "default"`` so the screen says so.
- **unit cost**: what an issue would cost today (``assembly_rollup.current_cost``: the H-05 costing
  in force), else the item's purchase price; **H** (holding cost per unit per year) = the
  parameters' amount, or ``% × unit cost ÷ 100`` with the parameters' % (else the organisation
  default %), 4 dp half up.
- **S** (ordering cost): the parameters', else the organisation default (None: not set).

``store(params, derived, user)`` writes D and σ on the parameters (``demand_source = derived``,
``derived_at``, ``derivation`` with the window, days, velocity, σ, lead time and cost) — the "Derive
from history" bulk action (H-11-T11 / T12).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.utils import timezone

from numo9.tenancy.context import org_context

from .eoq_models import DemandSource, EoqParameters, EoqSettings, HoldingMode

ZERO = Decimal(0)
Q4 = Decimal("0.0001")
DAYS_A_YEAR = Decimal(365)
HUNDRED = Decimal(100)


def q4(value: Decimal) -> Decimal:
    return value.quantize(Q4, rounding=ROUND_HALF_UP)


def settings_of(organisation: Any) -> EoqSettings:
    """The organisation's EOQ settings, created with the defaults on first use."""
    with org_context(organisation):
        found = EoqSettings._base_manager.filter(
            organisation_id=organisation.pk, deleted_at__isnull=True
        ).first()
        if found is None:
            found = EoqSettings(organisation=organisation)
            found.save()
        return found


def today_of(organisation: Any) -> dt.date:
    from numo9.orgsettings.locks import local_date

    return local_date(organisation, timezone.now())


@dataclass
class Demand:
    annual: Decimal
    daily: Decimal
    sigma: Decimal
    days: int
    window: int
    insufficient: bool


@dataclass
class Derived:
    demand: Demand
    lead_time_days: int
    lead_time_source: str  # "parameters" / "supplier" / "default"
    unit_cost: Decimal | None
    cost_source: str  # "costing" / "purchase_price" / "none"
    holding_cost: Decimal | None  # per unit per year
    holding_source: str  # "amount" / "percent" / "default_percent" / "none"
    holding_pct: Decimal | None
    ordering_cost: Decimal | None
    ordering_source: str  # "parameters" / "default" / "none"
    supplier_link: Any = None
    details: dict[str, Any] = field(default_factory=dict)


def window_velocities(organisation: Any, *, as_at: dt.date, window: int) -> dict[Any, Any]:
    """H-10 velocity and σ of every item × location of the window (one query; engines reuse it)."""
    from .analytics_movement import MovementQuery, velocities

    return velocities(organisation, MovementQuery(as_at=as_at, window=window))


def demand(
    organisation: Any,
    item: Any,
    location: Any,
    *,
    as_at: dt.date,
    window: int,
    pairs_map: dict[Any, Any] | None = None,
) -> Demand:
    """D and σ_d from the H-10 velocity of the window (module docstring); ``pairs_map`` — the
    window's velocities already computed (``window_velocities``)."""
    if pairs_map is None:
        from .analytics_movement import MovementQuery, velocities

        query = MovementQuery(
            as_at=as_at, window=window, location_id=location.pk if location is not None else None
        )
        pairs_map = velocities(organisation, query)
    pairs = [v for (item_id, _where), v in pairs_map.items() if item_id == item.pk]
    if location is not None:
        pairs = [v for v in pairs if v.location_id == location.pk]
    daily = sum((v.velocity for v in pairs), ZERO)
    sigma = sum((v.sigma * v.sigma for v in pairs), ZERO).sqrt() if pairs else ZERO
    days = max((v.days for v in pairs), default=0)
    insufficient = any(v.insufficient_history for v in pairs) or not pairs
    return Demand(
        annual=q4(max(daily, ZERO) * DAYS_A_YEAR),
        daily=q4(max(daily, ZERO)),
        sigma=q4(sigma),
        days=days,
        window=window,
        insufficient=insufficient,
    )


def preferred_link(organisation: Any, item: Any) -> Any:
    from numo9.items.models import ItemSupplier

    return (
        ItemSupplier._base_manager.filter(
            organisation_id=organisation.pk,
            item_id=item.pk,
            preferred=True,
            deleted_at__isnull=True,
        )
        .select_related("supplier")
        .first()
    )


def unit_cost(
    organisation: Any, item: Any, location: Any, day: dt.date
) -> tuple[Decimal | None, str]:
    """Today's issue cost at the location (or the default), else the purchase price."""
    from .assembly_rollup import current_cost
    from .locations import default_location

    where = location or default_location(organisation)
    with org_context(organisation):
        cost = current_cost(item, where, day)
    if cost > 0:
        return cost, "costing"
    if item.purchase_price is not None and Decimal(item.purchase_price) > 0:
        return Decimal(item.purchase_price), "purchase_price"
    return None, "none"


def derive(
    organisation: Any,
    item: Any,
    location: Any = None,
    *,
    params: EoqParameters | None = None,
    as_at: dt.date | None = None,
    settings: EoqSettings | None = None,
    demand_from_history: bool = True,
    pairs_map: dict[Any, Any] | None = None,
) -> Derived:
    """See the module docstring."""
    found = settings or settings_of(organisation)
    day = as_at or today_of(organisation)
    window = int(found.derive_window)
    if demand_from_history:
        history = demand(
            organisation, item, location, as_at=day, window=window, pairs_map=pairs_map
        )
    else:
        history = Demand(ZERO, ZERO, ZERO, 0, window, True)
    link = preferred_link(organisation, item)
    if params is not None and params.lead_time_days is not None:
        lead, lead_source = int(params.lead_time_days), "parameters"
    elif link is not None and link.lead_time_days is not None:
        lead, lead_source = int(link.lead_time_days), "supplier"
    else:
        lead, lead_source = int(found.default_lead_time_days), "default"
    cost, cost_source = unit_cost(organisation, item, location, day)
    holding: Decimal | None
    pct: Decimal | None = None
    if params is not None and params.holding_cost is not None:
        if params.holding_mode == HoldingMode.AMOUNT:
            holding, holding_source = Decimal(params.holding_cost), "amount"
        else:
            pct, holding_source = Decimal(params.holding_cost), "percent"
            holding = q4(pct * cost / HUNDRED) if cost is not None else None
    else:
        pct, holding_source = Decimal(found.default_holding_pct), "default_percent"
        holding = q4(pct * cost / HUNDRED) if cost is not None else None
    if holding is None:
        holding_source = "none"
    if params is not None and params.ordering_cost is not None:
        ordering, ordering_source = Decimal(params.ordering_cost), "parameters"
    elif found.default_ordering_cost is not None:
        ordering, ordering_source = Decimal(found.default_ordering_cost), "default"
    else:
        ordering, ordering_source = None, "none"
    return Derived(
        demand=history,
        lead_time_days=lead,
        lead_time_source=lead_source,
        unit_cost=cost,
        cost_source=cost_source,
        holding_cost=holding,
        holding_source=holding_source,
        holding_pct=pct,
        ordering_cost=ordering,
        ordering_source=ordering_source,
        supplier_link=link,
        details={"as_at": day.isoformat(), "window": window},
    )


def store(params: EoqParameters, derived: Derived) -> EoqParameters:
    """Write the derived D and σ on the parameters (module docstring); audited."""
    params.annual_demand = derived.demand.annual
    params.demand_sigma = derived.demand.sigma
    params.demand_source = DemandSource.DERIVED
    params.derived_at = timezone.now()
    params.derivation = {
        **derived.details,
        "days": derived.demand.days,
        "insufficient_history": derived.demand.insufficient,
        "velocity": str(derived.demand.daily),
        "sigma": str(derived.demand.sigma),
        "lead_time_days": derived.lead_time_days,
        "lead_time_source": derived.lead_time_source,
        "unit_cost": str(derived.unit_cost) if derived.unit_cost is not None else None,
        "cost_source": derived.cost_source,
    }
    params.save()
    return params


def derive_and_store(params: EoqParameters, *, as_at: dt.date | None = None) -> EoqParameters:
    organisation = params.organisation
    return store(
        params, derive(organisation, params.item, params.location, params=params, as_at=as_at)
    )
