"""Margins & price scenarios API (H-12-T10), under ``/api/v1/o/<org>/inventory/``.

- ``analytics/margins`` — GET: ``preset`` (the H-09 presets) or ``from`` / ``to``, ``group``
  (``sku`` / ``category`` / ``location`` / ``customer``), filters ``category`` (and its
  sub-categories), ``location``, ``customer``; body: period, group, rows (units, revenue, COGS —
  null when not costed —, gross profit, GM %, variable costs per kind and total, CM, CM %, per-unit
  figures), totals, the waterfall steps, the formula versions used and the facts' freshness.
- ``price-scenarios`` — GET the list (``status``, ``q``); POST a draft (``name``, ``items`` and / or
  ``category``, ``baseline_from`` / ``baseline_to``, ``price_list``, the change for every line),
  projected at once.
- ``price-scenarios/<id>`` — GET the scenario with lines, warnings in words, totals and the
  projection **disclaimer**; PATCH name, notes, baseline, price list, ``lines`` (per item: change
  type / value, elasticity, rounding, expected units), ``set`` (one change for the ``items`` named
  or every line), ``add_items`` / ``remove_items`` — re-projected; DELETE discards a draft (kept,
  status discarded).
- ``price-scenarios/<id>/project`` — POST: project again on today's rules, costs and prices.
- ``price-scenarios/compare?ids=a,b,c`` — GET up to 3 scenarios side by side with their baselines
  and the one with the highest Δ CM named.
- ``price-scenarios/<id>/apply`` — POST ``{price_list, effective_from, preview}``: the preview
  (old → new, nothing written) or the apply (``numo9.inventory.pricing_apply``); a scenario of more
  than 200 lines applies as a background job (202 with the job; H-12-T15) and
  ``price-scenarios/<id>/apply/<job>`` (GET) shows its progress and, once done, one row per line.
- ``pricing/variable-costs`` (GET, POST) and ``pricing/variable-costs/<id>`` (PATCH, DELETE) — the
  variable cost rules.
- ``pricing/settings`` — GET / PUT the minimum contribution margin of the guard rails.

Features ``inventory.pricing.read`` / ``inventory.pricing.write`` (402 without the Inventory
product); permissions ``inventory.pricing.view`` (reading), ``inventory.pricing.manage`` (scenarios,
rules, settings) and ``inventory.pricing.apply`` (apply, checked again by the service). Refusals
``{"code", "detail", "field"}`` (400; 403 for apply without the permission; 404 for another
organisation's record).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .analytics_api import DEFAULT_PRESET, PRESETS, preset_period, today
from .analytics_models import AnalyticsSettings, SalesItemFact
from .api import num
from .margins import GROUPS, MarginError, MarginQuery, MarginRow, margins, waterfall
from .models import InventoryError, Location
from .permissions import PRICING_APPLY, PRICING_MANAGE, PRICING_VIEW
from .price_scenarios import add_items, create_scenario, items_of_category, project_scenario
from .pricing_guards import describe
from .pricing_models import (
    MAX_ELASTICITY,
    ChangeType,
    CostBasisType,
    CostScope,
    PriceScenario,
    PriceScenarioLine,
    Rounding,
    ScenarioStatus,
    VariableCostKind,
    VariableCostRule,
)

READ = "inventory.pricing.read"
WRITE = "inventory.pricing.write"
MAX_COMPARE = 3
#: Scenarios with more lines than this apply as a background job (H-12-T15).
SYNC_APPLY_LINES = 200


def projection_disclaimer() -> str:
    return _(
        "Projections are estimates based on the baseline period, your elasticity and today's "
        "costs and variable cost rules. They are not forecasts, and no price changes until the "
        "scenario is applied."
    )


def _refuse(field: str, message: str, code: str = "inventory.pricing.parameter") -> InventoryError:
    return InventoryError.on(field, message, code)


def _guard(action: Any) -> Any:
    try:
        return action()
    except InventoryError as error:
        return error.as_response()
    except MarginError as error:
        return _refuse(error.field, str(error)).as_response()


def _m(value: Decimal | None) -> str | None:
    return f"{value:.2f}" if value is not None else None


def _p(value: Decimal | None) -> str | None:
    return f"{value}" if value is not None else None


def _found(model: Any, organisation: Any, ref: Any, field: str) -> Any:
    if not ref:
        return None
    try:
        found = model._base_manager.filter(
            organisation_id=organisation.pk, public_id=str(ref), deleted_at__isnull=True
        ).first()
    except (ValueError, ValidationError):
        found = None
    if found is None:
        raise _refuse(field, _("Nothing found for %(name)s.") % {"name": field})
    return found


def _date(value: Any, field: str) -> dt.date:
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError:
        raise _refuse(field, _("Enter a date as YYYY-MM-DD.")) from None


# ---- margins -------------------------------------------------------------------------------------


def _row_body(row: MarginRow, group: str, ref: str | None) -> dict[str, Any]:
    return {
        "key": ref,
        "code": row.code,
        "name": row.name,
        "costed": row.costed,
        "units": num(row.units),
        "revenue": _m(row.revenue),
        "cogs": _m(row.cogs) if row.costed or group != "sku" else None,
        "gross_profit": _m(row.gross_profit),
        "gm_pct": _p(row.gm_pct),
        "variable_costs": _m(row.variable_costs),
        "costs": {kind: _m(value) for kind, value in row.costs.items()},
        "cm": _m(row.cm),
        "cm_pct": _p(row.cm_pct),
        "price_per_unit": _m(row.price_per_unit),
        "gp_per_unit": _m(row.gp_per_unit),
        "cm_per_unit": _m(row.cm_per_unit),
    }


def _public_ids(group: str, keys: list[int]) -> dict[int, str]:
    from numo9.contacts.models import Contact
    from numo9.items.models import Item, ItemCategory

    model = {"sku": Item, "category": ItemCategory, "location": Location, "customer": Contact}[
        group
    ]
    return {
        pk: str(pid)
        for pk, pid in model._base_manager.filter(pk__in=keys).values_list(  # type: ignore[misc]
            "pk", "public_id"
        )
    }


def margins_body(organisation: Any, params: Any) -> dict[str, Any]:
    from numo9.contacts.models import Contact
    from numo9.items.models import ItemCategory

    from .analytics_refresh import freshness

    if params.get("from") or params.get("to"):
        start, end, preset = (
            _date(params.get("from"), "from"),
            _date(params.get("to"), "to"),
            "custom",
        )
    else:
        preset = params.get("preset") or DEFAULT_PRESET
        if preset not in PRESETS:
            raise _refuse(
                "preset", _("Choose one of: %(presets)s.") % {"presets": ", ".join(PRESETS)}
            )
        start, end = preset_period(organisation, preset, today(organisation))
    group = params.get("group") or "category"
    if group not in GROUPS:
        raise _refuse("group", _("Choose one of: %(groups)s.") % {"groups": ", ".join(GROUPS)})
    if end < start:
        raise _refuse("to", _("The period ends before it starts."))
    category = _found(ItemCategory, organisation, params.get("category"), "category")
    location = _found(Location, organisation, params.get("location"), "location")
    customer = _found(Contact, organisation, params.get("customer"), "customer")
    result = margins(
        organisation,
        MarginQuery(
            start,
            end,
            group=group,
            category_id=category.pk if category else None,
            location_id=location.pk if location else None,
            customer_id=customer.pk if customer else None,
        ),
    )
    refs = _public_ids(group, [r.key for r in result.rows if r.key is not None])
    return {
        "period": {"from": start.isoformat(), "to": end.isoformat(), "preset": preset},
        "group": group,
        "rows": [_row_body(r, group, refs.get(r.key) if r.key else None) for r in result.rows],
        "totals": _row_body(result.totals, "total", None),
        "waterfall": [{**s, "amount": _m(s["amount"])} for s in waterfall(result.totals)],
        "formulas": result.formulas,
        "freshness": freshness(organisation),
    }


MARGIN_PARAMETERS = [
    OpenApiParameter("preset", str, enum=list(PRESETS)),
    OpenApiParameter("from", OpenApiTypes.DATE),
    OpenApiParameter("to", OpenApiTypes.DATE),
    OpenApiParameter("group", str, enum=list(GROUPS)),
    OpenApiParameter("category", OpenApiTypes.UUID),
    OpenApiParameter("location", OpenApiTypes.UUID),
    OpenApiParameter("customer", OpenApiTypes.UUID),
]


class MarginsView(APIView):
    queryset = SalesItemFact._base_manager.none()

    @requires_permission(PRICING_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_analytics_margins",
        summary="Margins: revenue, COGS, gross profit, variable costs and contribution margin",
        parameters=MARGIN_PARAMETERS,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Any:
        return _guard(lambda: Response(margins_body(current_org(), request.query_params)))


# ---- scenarios -----------------------------------------------------------------------------------


def _item_ref(item: Any) -> dict[str, Any]:
    return {"id": str(item.public_id), "code": item.code, "name": item.name, "status": item.status}


def line_body(line: PriceScenarioLine) -> dict[str, Any]:
    delta = (
        Decimal(line.projected_price) - Decimal(line.current_price)
        if line.projected_price is not None and line.current_price is not None
        else None
    )
    return {
        "item": _item_ref(line.item),
        "current_price": _m(line.current_price),
        "change_type": line.change_type,
        "change_value": num(line.change_value),
        "elasticity": num(line.elasticity),
        "rounding": line.rounding,
        "expected_units": num(line.expected_units) if line.expected_units is not None else None,
        "unit_cost": _m(line.unit_cost),
        "baseline": {
            "units": num(line.baseline_units),
            "revenue": _m(line.baseline_revenue),
            "cogs": _m(line.baseline_cogs),
            "variable_costs": _m(line.baseline_variable_costs),
            "cm": _m(line.baseline_cm),
        },
        "projected": {
            "price": _m(line.projected_price),
            "units": num(line.projected_units),
            "revenue": _m(line.projected_revenue),
            "cogs": _m(line.projected_cogs),
            "variable_costs": _m(line.projected_variable_costs),
            "cm": _m(line.projected_cm),
        },
        "delta_price": _m(delta),
        "delta_cm": _m(Decimal(line.projected_cm) - Decimal(line.baseline_cm)),
        "warnings": [{**w, "message": describe(w)} for w in (line.warnings or [])],
    }


def scenario_summary(scenario: PriceScenario) -> dict[str, Any]:
    price_list = scenario.price_list
    applied = scenario.applied_price_list
    return {
        "id": str(scenario.public_id),
        "name": scenario.name,
        "status": scenario.status,
        "source": scenario.source,
        "baseline": {
            "from": scenario.baseline_from.isoformat(),
            "to": scenario.baseline_to.isoformat(),
        },
        "price_list": (
            {
                "id": str(price_list.public_id),
                "name": price_list.name,
                "currency": price_list.currency,
            }
            if price_list
            else None
        ),
        "currency": scenario.currency,
        "notes": scenario.notes,
        "projected_on": scenario.projected_on.isoformat() if scenario.projected_on else None,
        "totals": scenario.totals,
        "applied": (
            {
                "price_list": {"id": str(applied.public_id), "name": applied.name},
                "from": scenario.applied_from.isoformat() if scenario.applied_from else None,
                "at": scenario.applied_at.isoformat() if scenario.applied_at else None,
            }
            if applied
            else None
        ),
        "created_at": scenario.created_at.isoformat(),
        "estimate": True,
    }


def scenario_body(scenario: PriceScenario) -> dict[str, Any]:
    lines = scenario.lines.select_related("item").order_by("item__code", "id")
    return {
        **scenario_summary(scenario),
        "lines": [line_body(line) for line in lines],
        "disclaimer": projection_disclaimer(),
    }


def _scenario(organisation: Any, public_id: Any) -> PriceScenario:
    found: PriceScenario | None = (
        PriceScenario.objects.filter(public_id=public_id, deleted_at__isnull=True)
        .select_related("price_list", "applied_price_list")
        .first()
    )
    if found is None or found.organisation_id != organisation.pk:
        raise NotFound(_("There's no price scenario with this id."))
    return found


def _items(organisation: Any, refs: list[Any]) -> list[int]:
    from numo9.items.models import Item

    wanted = list(dict.fromkeys(str(r) for r in refs))
    found = {
        str(public_id): pk
        for public_id, pk in Item._base_manager.filter(
            organisation_id=organisation.pk, public_id__in=wanted, deleted_at__isnull=True
        ).values_list("public_id", "pk")
    }
    if len(found) != len(wanted):
        raise _refuse("items", _("Nothing found for one of the items."), "inventory.scenario.item")
    return [found[r] for r in wanted]


class ChangeSerializer(serializers.Serializer[Any]):
    change_type = serializers.ChoiceField(choices=ChangeType.values, required=False)
    change_value = serializers.DecimalField(max_digits=18, decimal_places=4, required=False)
    elasticity = serializers.DecimalField(
        max_digits=9,
        decimal_places=4,
        required=False,
        min_value=-MAX_ELASTICITY,
        max_value=MAX_ELASTICITY,
    )
    rounding = serializers.ChoiceField(choices=Rounding.values, required=False)


class ScenarioCreateSerializer(ChangeSerializer):
    name = serializers.CharField(max_length=120)
    items = serializers.ListField(child=serializers.UUIDField(), required=False, max_length=5000)
    category = serializers.UUIDField(required=False)
    baseline_from = serializers.DateField(required=False)
    baseline_to = serializers.DateField(required=False)
    price_list = serializers.UUIDField(required=False, allow_null=True)


class LineChangeSerializer(ChangeSerializer):
    item = serializers.UUIDField()
    expected_units = serializers.DecimalField(
        max_digits=18, decimal_places=6, required=False, allow_null=True, min_value=Decimal(0)
    )


class SetSerializer(ChangeSerializer):
    items = serializers.ListField(child=serializers.UUIDField(), required=False)


class ScenarioPatchSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=120, required=False)
    notes = serializers.CharField(required=False, allow_blank=True)
    baseline_from = serializers.DateField(required=False)
    baseline_to = serializers.DateField(required=False)
    price_list = serializers.UUIDField(required=False)
    lines = LineChangeSerializer(many=True, required=False)
    set = SetSerializer(required=False)
    add_items = serializers.ListField(
        child=serializers.UUIDField(), required=False, max_length=5000
    )
    remove_items = serializers.ListField(child=serializers.UUIDField(), required=False)


CHANGE_FIELDS = ("change_type", "change_value", "elasticity", "rounding")


def _valid(serializer: Any, data: Any) -> dict[str, Any]:
    given = serializer(data=data)
    given.is_valid(raise_exception=True)
    return dict(given.validated_data)


def create_from(organisation: Any, data: dict[str, Any], user: Any) -> PriceScenario:
    from numo9.items.models import ItemCategory, PriceList

    item_ids = _items(organisation, data.get("items") or [])
    if data.get("category"):
        category = _found(ItemCategory, organisation, data["category"], "category")
        item_ids += items_of_category(organisation, category)
    baseline = None
    if data.get("baseline_from") or data.get("baseline_to"):
        if not (data.get("baseline_from") and data.get("baseline_to")):
            raise _refuse("baseline_to", _("Choose both dates of the baseline period."))
        baseline = (data["baseline_from"], data["baseline_to"])
    price_list: Any = "default"
    if "price_list" in data:
        price_list = _found(PriceList, organisation, data["price_list"], "price_list")
    changes = {k: data[k] for k in CHANGE_FIELDS if k in data}
    return create_scenario(
        organisation,
        name=data["name"],
        item_ids=item_ids,
        user=user,
        baseline=baseline,
        price_list=price_list,
        **changes,
    )


@transaction.atomic
def patch(scenario: PriceScenario, data: dict[str, Any]) -> PriceScenario:
    from numo9.items.models import PriceList

    from .price_scenarios import require_draft

    require_draft(scenario)
    organisation = scenario.organisation
    for field in ("name", "notes", "baseline_from", "baseline_to"):
        if field in data:
            setattr(scenario, field, data[field])
    if "price_list" in data:
        scenario.price_list = _found(PriceList, organisation, data["price_list"], "price_list")
    scenario.save()
    if data.get("add_items"):
        add_items(scenario, _items(organisation, data["add_items"]))
    if data.get("remove_items"):  # after adding: an item in both lists ends up removed
        scenario.lines.filter(item_id__in=_items(organisation, data["remove_items"])).delete()
    by_item = {line.item_id: line for line in scenario.lines.all()}
    touched: dict[int, PriceScenarioLine] = {}
    if "set" in data:
        chosen = data["set"]
        targets = (
            [by_item[i] for i in _items(organisation, chosen["items"]) if i in by_item]
            if chosen.get("items")
            else list(by_item.values())
        )
        for line in targets:
            for field in CHANGE_FIELDS:
                if field in chosen:
                    setattr(line, field, chosen[field])
            touched[line.item_id] = line
    for change in data.get("lines") or []:
        item_id = _items(organisation, [change["item"]])[0]
        found = by_item.get(item_id)
        if found is None:
            raise _refuse("lines", _("This item isn't in the scenario."), "inventory.scenario.item")
        for field in (*CHANGE_FIELDS, "expected_units"):
            if field in change:
                setattr(found, field, change[field])
        touched[item_id] = found
    for line in touched.values():
        line.clean()
        line.save()
    return project_scenario(scenario)


class ScenarioListView(APIView):
    queryset = PriceScenario._base_manager.none()

    @requires_permission(PRICING_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_price_scenarios",
        summary="Price scenarios (drafts, applied, discarded)",
        parameters=[
            OpenApiParameter("status", str, enum=list(ScenarioStatus.values)),
            OpenApiParameter("q", str),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = PriceScenario.objects.filter(deleted_at__isnull=True).select_related(
            "price_list", "applied_price_list"
        )
        status = request.query_params.get("status")
        if status:
            rows = rows.filter(status=status)
        if request.query_params.get("q"):
            rows = rows.filter(name__icontains=request.query_params["q"])
        return Response({"results": [scenario_summary(s) for s in rows[:200]]})

    @requires_permission(PRICING_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_price_scenarios_create",
        summary="Create a draft price scenario for items or a category (projected at once)",
        request=ScenarioCreateSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Any:
        data = _valid(ScenarioCreateSerializer, request.data)
        organisation = current_org()
        return _guard(
            lambda: Response(
                scenario_body(create_from(organisation, data, request.user)), status=201
            )
        )


class ScenarioDetailView(APIView):
    queryset = PriceScenario._base_manager.none()

    @requires_permission(PRICING_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_price_scenario",
        summary="A price scenario with its lines, warnings, totals and the projection disclaimer",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(scenario_body(_scenario(current_org(), public_id)))

    @requires_permission(PRICING_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_price_scenario_update",
        summary="Change a draft scenario (name, baseline, list, lines, items) and project it again",
        request=ScenarioPatchSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Any:
        scenario = _scenario(current_org(), public_id)
        data = _valid(ScenarioPatchSerializer, request.data)
        return _guard(lambda: Response(scenario_body(patch(scenario, data))))

    @requires_permission(PRICING_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_price_scenario_discard",
        summary="Discard a draft scenario (kept as discarded; prices never changed)",
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def delete(self, request: Request, org: Any, public_id: Any) -> Any:
        from .price_scenarios import require_draft

        scenario = _scenario(current_org(), public_id)

        def discard() -> Response:
            require_draft(scenario)
            scenario.status = ScenarioStatus.DISCARDED
            scenario.save()
            return Response(scenario_summary(scenario))

        return _guard(discard)


class ScenarioProjectView(APIView):
    queryset = PriceScenario._base_manager.none()

    @requires_permission(PRICING_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_price_scenario_project",
        summary="Project a draft scenario again on today's prices, costs and rules",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Any:
        from .price_scenarios import require_draft

        scenario = _scenario(current_org(), public_id)

        def project() -> Response:
            require_draft(scenario)
            return Response(scenario_body(project_scenario(scenario)))

        return _guard(project)


def compare_body(organisation: Any, ids: list[str]) -> dict[str, Any]:
    if not ids:
        raise _refuse("ids", _("Choose the scenarios to compare."), "inventory.scenario.compare")
    if len(ids) > MAX_COMPARE:
        raise _refuse(
            "ids",
            _("Compare at most %(max)s scenarios at a time.") % {"max": MAX_COMPARE},
            "inventory.scenario.compare",
        )
    scenarios = []
    for ref in ids:
        try:
            scenarios.append(_scenario(organisation, ref))
        except (NotFound, ValidationError, ValueError):
            raise _refuse("ids", _("Nothing found for one of the scenarios.")) from None
    best = max(
        scenarios,
        key=lambda s: Decimal((s.totals or {}).get("delta_cm") or "-Infinity"),
    )
    return {
        "scenarios": [scenario_summary(s) for s in scenarios],
        "best": str(best.public_id) if len(scenarios) > 1 else None,
        "disclaimer": projection_disclaimer(),
    }


class ScenarioCompareView(APIView):
    queryset = PriceScenario._base_manager.none()

    @requires_permission(PRICING_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_price_scenarios_compare",
        summary="Compare up to 3 price scenarios with their baselines",
        parameters=[OpenApiParameter("ids", str, description="Comma-separated scenario ids")],
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Any:
        ids = [i for i in (request.query_params.get("ids") or "").split(",") if i.strip()]
        return _guard(lambda: Response(compare_body(current_org(), ids)))


class ApplySerializer(serializers.Serializer[Any]):
    price_list = serializers.UUIDField()
    effective_from = serializers.DateField()
    preview = serializers.BooleanField(default=False)


def job_body(run: Any) -> dict[str, Any]:
    """An apply job (H-12-T15): status and progress; once done, the apply result (counts, one row
    per line, audit batch)."""
    result = run.result if isinstance(run.result, dict) else {}
    done = run.status in ("succeeded", "failed", "dead")
    return {
        "applied": bool(result.get("applied")) and run.status == "succeeded",
        "counts": result.get("counts"),
        "rows": result.get("rows", []),
        "audit_batch": result.get("audit_batch"),
        "job": {
            "id": str(run.public_id),
            "status": run.status,
            "done": done,
            "progress": {"done": run.progress_done, "total": run.progress_total},
            "error": run.error_message,
        },
    }


def apply_body(
    organisation: Any, scenario: PriceScenario, data: dict[str, Any], user: Any
) -> Response:
    from numo9.items.models import PriceList

    from .pricing_apply import apply_preview, apply_scenario, start_apply_job

    price_list = _found(PriceList, organisation, data["price_list"], "price_list")
    if data["preview"]:
        return Response(apply_preview(scenario, price_list, data["effective_from"], user))
    if scenario.lines.count() > SYNC_APPLY_LINES:
        run = start_apply_job(scenario, price_list, data["effective_from"], user)
        return Response(job_body(run), status=202)
    return Response(apply_scenario(scenario, price_list, data["effective_from"], user))


class ScenarioApplyView(APIView):
    queryset = PriceScenario._base_manager.none()

    @requires_permission(PRICING_APPLY.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_price_scenario_apply",
        summary="Preview or apply a scenario to a price list from an effective date",
        request=ApplySerializer,
        responses={200: OpenApiTypes.OBJECT, 202: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Any:
        organisation = current_org()
        scenario = _scenario(organisation, public_id)
        data = _valid(ApplySerializer, request.data)
        return _guard(lambda: apply_body(organisation, scenario, data, request.user))


class ScenarioApplyJobView(APIView):
    queryset = PriceScenario._base_manager.none()

    @requires_permission(PRICING_APPLY.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_price_scenario_apply_job",
        summary="Progress and per-row result of a scenario applied in the background",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any, job_id: Any) -> Response:
        from numo9.jobs.models import JobRun

        from .pricing_apply import JOB

        scenario = _scenario(current_org(), public_id)
        run = JobRun.objects.filter(
            public_id=job_id,
            task_name=JOB,
            created_by=request.user,
            payload__scenario=str(scenario.public_id),
        ).first()
        if run is None:
            raise NotFound(_("There's no apply job with this id."))
        return Response(job_body(run))


# ---- variable cost rules and settings ------------------------------------------------------------


def rule_body(rule: VariableCostRule) -> dict[str, Any]:
    def ref(obj: Any, *fields: str) -> dict[str, Any] | None:
        if obj is None:
            return None
        return {"id": str(obj.public_id), **{f: getattr(obj, f) for f in fields}}

    return {
        "id": str(rule.public_id),
        "scope": rule.scope,
        "item": ref(rule.item, "code", "name"),
        "category": ref(rule.category, "name"),
        "kind": rule.kind,
        "name": rule.name,
        "basis": rule.basis,
        "value": num(rule.value),
        "account": ref(rule.account, "code", "name"),
        "effective_from": rule.effective_from.isoformat(),
        "effective_to": rule.effective_to.isoformat() if rule.effective_to else None,
    }


class RuleSerializer(serializers.Serializer[Any]):
    scope = serializers.ChoiceField(choices=CostScope.values)
    item = serializers.UUIDField(required=False, allow_null=True)
    category = serializers.UUIDField(required=False, allow_null=True)
    kind = serializers.ChoiceField(choices=VariableCostKind.values)
    name = serializers.CharField(max_length=80, required=False, allow_blank=True)
    basis = serializers.ChoiceField(choices=CostBasisType.values)
    value = serializers.DecimalField(max_digits=18, decimal_places=4)
    account = serializers.UUIDField(required=False, allow_null=True)
    effective_from = serializers.DateField()
    effective_to = serializers.DateField(required=False, allow_null=True)


def save_rule(
    organisation: Any, rule: VariableCostRule, data: dict[str, Any], user: Any
) -> VariableCostRule:
    from numo9.items.models import Item, ItemCategory
    from numo9.ledger.models import Account

    for field, model in (("item", Item), ("category", ItemCategory), ("account", Account)):
        if field in data:
            setattr(
                rule,
                field,
                _found(model, organisation, data[field], field) if data[field] else None,
            )
    for field in ("scope", "kind", "name", "basis", "value", "effective_from", "effective_to"):
        if field in data:
            setattr(rule, field, data[field])
    if rule.pk is None:
        rule.organisation = organisation
        rule.created_by = user
    rule.save()
    return rule


class RuleListView(APIView):
    queryset = VariableCostRule._base_manager.none()

    @requires_permission(PRICING_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_variable_cost_rules",
        summary="Variable cost rules (freight-out, commissions, payment processing, packaging)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rules = VariableCostRule.objects.filter(deleted_at__isnull=True).select_related(
            "item", "category", "account"
        )
        return Response({"results": [rule_body(r) for r in rules]})

    @requires_permission(PRICING_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_variable_cost_rules_create",
        summary="Add a variable cost rule",
        request=RuleSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Any:
        data = _valid(RuleSerializer, request.data)
        organisation = current_org()
        return _guard(
            lambda: Response(
                rule_body(save_rule(organisation, VariableCostRule(), data, request.user)),
                status=201,
            )
        )


class RuleDetailView(APIView):
    queryset = VariableCostRule._base_manager.none()

    def _rule(self, public_id: Any) -> VariableCostRule:
        found: VariableCostRule | None = VariableCostRule.objects.filter(
            public_id=public_id, deleted_at__isnull=True
        ).first()
        organisation = current_org()
        if found is None or organisation is None or found.organisation_id != organisation.pk:
            raise NotFound(_("There's no variable cost rule with this id."))
        return found

    @requires_permission(PRICING_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_variable_cost_rule_update",
        summary="Change a variable cost rule",
        request=RuleSerializer(partial=True),
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Any:
        rule = self._rule(public_id)
        given = RuleSerializer(data=request.data, partial=True)
        given.is_valid(raise_exception=True)
        data = dict(given.validated_data)
        return _guard(
            lambda: Response(rule_body(save_rule(current_org(), rule, data, request.user)))
        )

    @requires_permission(PRICING_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_variable_cost_rule_delete",
        summary="Delete a variable cost rule (soft delete, audited)",
        responses={204: None},
    )
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        self._rule(public_id).soft_delete()
        return Response(status=204)


class PricingSettingsSerializer(serializers.Serializer[Any]):
    min_margin_pct = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=Decimal("-99.99"), max_value=Decimal("99.99")
    )


def settings_body(organisation: Any) -> dict[str, Any]:
    from .pricing_guards import min_margin

    return {"min_margin_pct": f"{min_margin(organisation):.2f}"}


class PricingSettingsView(APIView):
    queryset = AnalyticsSettings._base_manager.none()

    @requires_permission(PRICING_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_pricing_settings_get",
        summary="The minimum contribution margin of the price guard rails",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(settings_body(current_org()))

    @requires_permission(PRICING_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_pricing_settings_put",
        summary="Change the minimum contribution margin of the price guard rails (audited)",
        request=PricingSettingsSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any) -> Response:
        data = _valid(PricingSettingsSerializer, request.data)
        organisation = current_org()
        row = AnalyticsSettings.objects.filter(deleted_at__isnull=True).first()
        if row is None:
            row = AnalyticsSettings(organisation=organisation)
            row.created_by = request.user  # type: ignore[assignment]
        row.min_margin_pct = data["min_margin_pct"]
        row.save()
        return Response(settings_body(organisation))
