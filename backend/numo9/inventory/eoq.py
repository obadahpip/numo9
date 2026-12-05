"""The EOQ reorder engine (H-11-T09): how much and when to reorder, from the Formula Registry.

``EoqEngine(organisation, on=None).suggest(item, location=None)`` → ``EoqResult``:

1. **parameters** — the item's ``EoqParameters`` for the location, else its every-location row,
   else none (organisation defaults and history only); inputs resolved by
   ``eoq_derive.derive``: D (typed / stored, else derived live from H-10 velocity × 365), σ_d, L
   (parameters → preferred supplier → organisation default, flagged), H (amount, or % × current
   unit cost), S (parameters → organisation default);
2. **guards, each explained** (``status`` + ``message``, the suggestion withheld):
   ``no_demand`` (D = 0 or none — no EOQ), ``no_holding_cost`` (H unknown or 0: the EOQ divides by
   it, §3.5), ``no_ordering_cost`` (S not set), ``no_formula`` (no approved version applies),
   ``formula_error`` (the formula refused the inputs, or gave a negative / zero / non-finite
   result — logged as a warning with the key, version and inputs);
3. **EOQ** = approved ``inventory.eoq`` (D, S, H); **safety stock** = the typed value, else
   ``inventory.safety_stock`` (z = norm_ppf(service level), σ_d, L); **reorder point** =
   ``inventory.reorder_point`` (d = D ÷ 365, L, SS). Shown to 2 decimals (half up);
4. **suggested quantity** = the EOQ rounded up to whole units (count units) or the item's precision
   and then to a multiple of the preferred supplier's MOQ / pack (``suggestions.round_up``, H-07)
   — Wilson D 1200, S 50, H 2 → EOQ 244.95 → 245;
5. **versions** — key → ``version_ref`` of every formula used (stored with each suggestion,
   H-11-T10) and the **explanation** payload: per formula its expression, version, owner,
   inputs (label, unit, value) and result, plus notes (lead time from the default, demand derived,
   insufficient history, holding cost from a % of cost, typed safety stock).

The engine caches the settings, the window's H-10 velocities and the resolved formulas, so one
engine serves a whole suggestions list.
"""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.formulas.evaluator import FormulaError, evaluate
from numo9.formulas.models import Formula
from numo9.formulas.services import evaluate_version, resolve, version_ref
from numo9.tenancy.context import org_context

from .eoq_derive import DAYS_A_YEAR, Derived, derive, settings_of, today_of, window_velocities
from .eoq_formulas import EOQ_KEY, REORDER_POINT_KEY, SAFETY_STOCK_KEY
from .eoq_models import EoqParameters
from .suggestions import round_up

logger = logging.getLogger("numo9.inventory.eoq")

ZERO = Decimal(0)
CENT = Decimal("0.01")
HUNDRED = Decimal(100)
OK = "ok"


def q2(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class FormulaUse:
    formula: Formula
    inputs: dict[str, Decimal]
    result: Decimal

    def payload(self) -> dict[str, Any]:
        schema = {str(row.get("name")): row for row in self.formula.inputs or []}
        return {
            **version_ref(self.formula),
            "expression": self.formula.expression,
            "unit": self.formula.output_unit,
            "inputs": [
                {
                    "name": name,
                    "label": schema.get(name, {}).get("label", name),
                    "unit": schema.get(name, {}).get("unit", ""),
                    "value": str(value),
                }
                for name, value in self.inputs.items()
            ],
            "result": str(q2(self.result)),
        }


@dataclass
class EoqResult:
    item: Any
    location: Any
    status: str
    message: str = ""
    eoq: Decimal | None = None  # 2 dp
    eoq_raw: Decimal | None = None
    safety_stock: Decimal | None = None
    reorder_point: Decimal | None = None
    qty: Decimal | None = None  # suggested, rounded to units / MOQ
    moq: Decimal | None = None
    inputs: dict[str, Any] = field(default_factory=dict)
    notes: list[dict[str, str]] = field(default_factory=list)
    formulas: dict[str, FormulaUse] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status == OK

    @property
    def versions(self) -> dict[str, dict[str, Any]]:
        """Key → version reference of every formula used."""
        return {key: version_ref(use.formula) for key, use in self.formulas.items()}

    def explanation(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "message": self.message,
            "eoq": str(self.eoq) if self.eoq is not None else None,
            "safety_stock": str(self.safety_stock) if self.safety_stock is not None else None,
            "reorder_point": str(self.reorder_point) if self.reorder_point is not None else None,
            "qty": str(self.qty) if self.qty is not None else None,
            "moq": str(self.moq) if self.moq is not None else None,
            "inputs": {
                k: (str(v) if isinstance(v, Decimal) else v) for k, v in self.inputs.items()
            },
            "notes": self.notes,
            "formulas": [use.payload() for use in self.formulas.values()],
        }


class EoqEngine:
    """See the module docstring."""

    def __init__(self, organisation: Any, *, on: dt.date | None = None) -> None:
        self.organisation = organisation
        self.on = on or today_of(organisation)
        self.settings = settings_of(organisation)
        self._velocities: dict[Any, Any] | None = None
        self._formulas: dict[str, Formula | None] = {}

    # ---- caches ----------------------------------------------------------------------------

    def velocities(self) -> dict[Any, Any]:
        if self._velocities is None:
            self._velocities = window_velocities(
                self.organisation, as_at=self.on, window=int(self.settings.derive_window)
            )
        return self._velocities

    def formula(self, key: str) -> Formula | None:
        if key not in self._formulas:
            self._formulas[key] = resolve(key, organisation=self.organisation, on=self.on)
        return self._formulas[key]

    def parameters(self, item: Any, location: Any) -> EoqParameters | None:
        """The location's own row, else the every-location row."""
        with org_context(self.organisation):
            rows = {
                p.location_id: p
                for p in EoqParameters._base_manager.filter(
                    organisation_id=self.organisation.pk, item_id=item.pk, deleted_at__isnull=True
                )
            }
        if location is not None and location.pk in rows:
            return rows[location.pk]
        return rows.get(None)

    # ---- the suggestion --------------------------------------------------------------------

    def _evaluate(self, key: str, inputs: dict[str, Decimal]) -> FormulaUse:
        formula = self.formula(key)
        if formula is None:
            raise LookupError(key)
        value = evaluate_version(formula, inputs).value
        if value < 0:
            raise FormulaError(
                "formulas.negative", _("The formula gave a negative result (%(value)s)."),
                value=str(q2(value)),
            )  # fmt: skip
        return FormulaUse(formula, inputs, value)

    def suggest(self, item: Any, location: Any = None) -> EoqResult:
        params = self.parameters(item, location)
        need_history = (
            params is None
            or params.annual_demand is None
            or (params.demand_sigma is None and params.safety_stock is None)
        )
        derived = derive(
            self.organisation,
            item,
            location,
            params=params,
            as_at=self.on,
            settings=self.settings,
            demand_from_history=need_history,
            pairs_map=self.velocities() if need_history else None,
        )
        result = EoqResult(item=item, location=location, status=OK)
        self._inputs(result, params, derived)
        link = derived.supplier_link
        result.moq = (
            Decimal(link.min_order_qty) if link is not None and link.min_order_qty else None
        )
        guard = self._guard(result, item)
        if guard:
            return guard
        try:
            self._compute(result, params)
        except LookupError as missing:
            result.status = "no_formula"
            result.message = _(
                "No approved %(key)s formula applies on %(date)s: approve one in the Formula "
                "Registry."
            ) % {"key": str(missing.args[0]), "date": self.on.isoformat()}
            return result
        except FormulaError as error:
            logger.warning(
                "EOQ formula refused for item %s: %s (%s) inputs=%s",
                item.pk,
                error.code,
                error.message,
                {k: str(v) for k, v in result.inputs.items()},
            )
            result.status = "formula_error"
            result.message = _(
                "The suggestion is withheld: the formula gave no usable result for %(item)s "
                "(%(reason)s). Review its parameters or the formula."
            ) % {"item": item.code, "reason": error.message}
            result.eoq = result.eoq_raw = result.safety_stock = result.reorder_point = None
            return result
        assert result.eoq_raw is not None  # noqa: S101 — set by _compute
        result.qty = round_up(result.eoq_raw, item, result.moq)
        return result

    def _inputs(self, result: EoqResult, params: EoqParameters | None, derived: Derived) -> None:
        typed_d = params is not None and params.annual_demand is not None
        annual = Decimal(params.annual_demand) if typed_d and params else derived.demand.annual
        sigma = (
            Decimal(params.demand_sigma)
            if params is not None and params.demand_sigma is not None
            else derived.demand.sigma
        )
        service = (
            Decimal(params.service_level)
            if params is not None and params.service_level is not None
            else Decimal(self.settings.default_service_level)
        )
        result.inputs = {
            "D": annual,
            "S": derived.ordering_cost,
            "H": derived.holding_cost,
            "L": Decimal(derived.lead_time_days),
            "sigma_d": sigma,
            "service_level": service,
            "unit_cost": derived.unit_cost,
            "holding_pct": derived.holding_pct,
        }
        notes = result.notes
        if not typed_d:
            notes.append(
                {
                    "code": "demand_from_history",
                    "text": _("Annual demand from the last %(days)s days of sales × 365.")
                    % {"days": derived.demand.window},
                }
            )
            if derived.demand.insufficient:
                notes.append(
                    {
                        "code": "insufficient_history",
                        "text": _("Less sales history than the window: demand may be off."),
                    }
                )
        elif params is not None and params.demand_source == "derived":
            notes.append(
                {"code": "demand_derived", "text": _("Annual demand derived from history.")}
            )
        if derived.lead_time_source == "default":
            notes.append(
                {
                    "code": "lead_time_default",
                    "text": _(
                        "No supplier lead time: the organisation default of %(days)s days is used."
                    )
                    % {"days": derived.lead_time_days},
                }
            )
        if derived.holding_source in ("percent", "default_percent") and derived.holding_pct:
            notes.append(
                {
                    "code": "holding_percent",
                    "text": _("Holding cost = %(pct)s %% of the unit cost %(cost)s a year.")
                    % {"pct": derived.holding_pct.normalize(), "cost": derived.unit_cost},
                }
            )
        if params is not None and params.safety_stock is not None:
            notes.append({"code": "safety_stock_typed", "text": _("Safety stock typed by hand.")})

    def _guard(self, result: EoqResult, item: Any) -> EoqResult | None:
        inputs = result.inputs
        annual, holding, ordering = inputs["D"], inputs["H"], inputs["S"]
        if annual is None or annual <= 0:
            result.status = "no_demand"
            result.message = _(
                "No demand for %(item)s (D = 0): there is no order quantity to suggest. Enter "
                "an annual demand or wait for sales history."
            ) % {"item": item.code}
        elif holding is None:
            result.status = "no_holding_cost"
            result.message = _(
                "The holding cost of %(item)s is unknown: enter it, or a unit cost so a %% of it "
                "can be used."
            ) % {"item": item.code}
        elif holding <= 0:
            result.status = "no_holding_cost"
            result.message = _(
                "The holding cost of %(item)s is 0: the EOQ divides by it. Enter a holding cost "
                "above 0."
            ) % {"item": item.code}
        elif ordering is None:
            result.status = "no_ordering_cost"
            result.message = _(
                "Enter an ordering cost (S) for %(item)s, or a default in the EOQ settings."
            ) % {"item": item.code}
        else:
            return None
        return result

    def _compute(self, result: EoqResult, params: EoqParameters | None) -> None:
        inputs = result.inputs
        annual, lead = inputs["D"], inputs["L"]
        eoq = self._evaluate(EOQ_KEY, {"D": annual, "S": inputs["S"], "H": inputs["H"]})
        if eoq.result <= 0:
            raise FormulaError(
                "formulas.negative", _("The EOQ formula gave %(value)s."), value=str(eoq.result)
            )
        result.formulas[EOQ_KEY] = eoq
        result.eoq_raw, result.eoq = eoq.result, q2(eoq.result)
        if params is not None and params.safety_stock is not None:
            safety = Decimal(params.safety_stock)
        else:
            z = evaluate("norm_ppf(p)", {"p": inputs["service_level"] / HUNDRED})
            inputs["z"] = z
            use = self._evaluate(
                SAFETY_STOCK_KEY, {"z": z, "sigma_d": inputs["sigma_d"], "L": lead}
            )
            result.formulas[SAFETY_STOCK_KEY] = use
            safety = use.result
        result.safety_stock = q2(safety)
        daily = annual / DAYS_A_YEAR
        inputs["d"] = daily.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        rop = self._evaluate(REORDER_POINT_KEY, {"d": daily, "L": lead, "SS": safety})
        result.formulas[REORDER_POINT_KEY] = rop
        result.reorder_point = q2(rop.result)


# ---- the H-07 suggestions provider (H-11-T10) -------------------------------------------------

_engine: ContextVar[EoqEngine | None] = ContextVar("numo9_eoq_engine", default=None)


@contextmanager
def engine_scope(organisation: Any) -> Iterator[EoqEngine]:
    """One engine (cached settings, velocities, formulas) for every rule of a suggestions list."""
    engine = EoqEngine(organisation)
    token = _engine.set(engine)
    try:
        yield engine
    finally:
        _engine.reset(token)


def eoq_for_rule(rule: Any) -> EoqResult:
    """The EOQ of a "use EOQ" reorder rule (item × location) — ``suggestions`` calls it."""
    engine = _engine.get()
    if engine is None or engine.organisation.pk != rule.organisation_id:
        engine = EoqEngine(rule.organisation)
    return engine.suggest(rule.item, rule.location)


__all__ = ["EoqEngine", "EoqResult", "FormulaUse", "engine_scope", "eoq_for_rule"]


# ---- auto-draft (H-11 business rule; EoqSettings.auto_draft) ----------------------------------


def auto_draft(organisation: Any) -> list[Any]:
    """With the organisation's **auto-draft** setting on: draft POs (never submitted) for the
    suggestions to order that have a supplier and whose item isn't already on a draft PO (so the
    nightly run never piles up drafts). Off (default): nothing — suggestions need a user action."""
    from numo9.purchases.models import PurchaseOrderLine, PurchaseOrderStatus

    from .purchase_drafts import Pick, create_draft_pos
    from .suggestions import suggest

    if not settings_of(organisation).auto_draft:
        return []
    with org_context(organisation):
        drafted = set(
            PurchaseOrderLine._base_manager.filter(
                organisation_id=organisation.pk,
                document__status=PurchaseOrderStatus.DRAFT,
                document__deleted_at__isnull=True,
                item__isnull=False,
            ).values_list("item_id", flat=True)
        )
        picks = [
            Pick(s.rule)
            for s in suggest(organisation)
            if s.qty > 0 and s.supplier is not None and s.item.pk not in drafted
        ]
        if not picks:
            return []
        return create_draft_pos(organisation, None, picks)
