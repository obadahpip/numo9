"""Reorder APIs (H-07-T11), under ``/api/v1/o/<org>/inventory/``.

- ``reorder-rules?item=&location=`` — ``GET`` the live rules (with the item, location, on hand,
  available and the open alert);
- ``items/<id>/reorder-rules`` — ``GET`` the item's rules per location (the Stock tab's reorder
  card: every active location, its rule or none, on hand, available, open alert); ``PUT``
  ``{rules: [{location, reorder_point, reorder_qty, max_level, use_eoq, alert_on}]}`` replaces
  them in one save: listed locations are created / updated, the others' rules removed (soft) —
  each change audited and re-evaluated for alerts on commit;
- ``low-stock-alerts?status=open|resolved|all&item=&location=`` — ``GET`` the alerts (open by
  default) with ``counts`` and the number of items below their point (the list badges);
- ``reorder/suggestions?location=&all=`` — ``GET`` the suggestions grouped by preferred supplier
  (H-07-T04): each row with on hand, available, on order, point, reorder qty, max level, EOQ and
  its status, MOQ, suggested qty, unit cost and amount; ``count`` = rows to order (the menu badge);
- ``reorder/purchase-orders`` — ``POST`` ``{lines: [{rule, qty?, supplier?}]}``: the draft POs
  (H-07-T05), one per supplier — each with id, supplier, line count, total and its editor link.
  Needs the purchase-order write permission and feature too;
- ``stock-take-settings`` — ``GET`` / ``PUT`` ``{separate_approver}`` (H-07-T10 SoD setting).

Features ``inventory.items.read`` / ``.write`` (creating POs: ``accounting.purchase_orders.write``
with ``inventory.items.read`` checked in the view); permissions ``inventory.stock.view`` /
``.manage`` (POs: ``purchases.orders.write``; the SoD setting: ``inventory.stock.post``).
Refusals answer ``{"code", "detail", "field"}`` (400 / 409).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import Count
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import require_feature, requires_feature
from numo9.items.models import Item
from numo9.purchases.permissions import PO_WRITE
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .api import READ, WRITE, flag, item_ref, location_ref, money, num, one_location
from .documents_api import guarded
from .models import (
    AlertBasis,
    AlertStatus,
    Location,
    LocationStatus,
    LowStockAlert,
    ReorderRule,
    StockLevel,
)
from .permissions import STOCK_MANAGE, STOCK_POST, STOCK_VIEW
from .reorder import compared_qty, rule_changed
from .suggestions import Suggestion, grouped, suggest

PO_WRITE_FEATURE = "accounting.purchase_orders.write"


def _alert_body(alert: LowStockAlert | None) -> dict[str, Any] | None:
    if alert is None:
        return None
    return {
        "id": str(alert.public_id),
        "status": alert.status,
        "qty": num(alert.qty),
        "reorder_point": num(alert.reorder_point),
        "basis": alert.basis,
        "opened_at": alert.opened_at.isoformat(),
        "resolved_at": alert.resolved_at.isoformat() if alert.resolved_at else None,
    }


def rule_body(rule: ReorderRule | None) -> dict[str, Any] | None:
    if rule is None:
        return None
    return {
        "id": str(rule.public_id),
        "reorder_point": num(rule.reorder_point),
        "reorder_qty": num(rule.reorder_qty),
        "max_level": num(rule.max_level) if rule.max_level is not None else None,
        "use_eoq": rule.use_eoq,
        "alert_on": rule.alert_on,
    }


def _levels(item_ids: list[int]) -> dict[tuple[int, int], StockLevel]:
    return {
        (lvl.item_id, lvl.location_id): lvl
        for lvl in StockLevel.objects.filter(item_id__in=item_ids)
    }


def _open_alerts(item_ids: list[int]) -> dict[tuple[int, int], LowStockAlert]:
    return {
        (a.item_id, a.location_id): a
        for a in LowStockAlert.objects.filter(item_id__in=item_ids, status=AlertStatus.OPEN)
    }


def _stock(level: StockLevel | None) -> dict[str, str]:
    return {
        "on_hand": num(level.qty_on_hand if level is not None else 0),
        "available": num(compared_qty(level, AlertBasis.AVAILABLE)),
    }


class ReorderRuleListView(APIView):
    queryset = ReorderRule._base_manager.none()  # tenant sweep: rows of ReorderRule

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_reorder_rules_list",
        summary="Reorder rules (item × location)",
        parameters=[
            OpenApiParameter("item", OpenApiTypes.UUID),
            OpenApiParameter("location", OpenApiTypes.UUID),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rules = ReorderRule.objects.filter(deleted_at__isnull=True).select_related(
            "item", "item__base_unit", "location"
        )
        if request.query_params.get("item"):
            rules = rules.filter(item__public_id=_uuid(request.query_params["item"], "item"))
        if request.query_params.get("location"):
            rules = rules.filter(location=one_location(request.query_params["location"]))
        found = list(rules.order_by("item__code", "location__code"))
        ids = sorted({r.item_id for r in found})
        levels, alerts = _levels(ids), _open_alerts(ids)
        return Response(
            {
                "count": len(found),
                "results": [
                    {
                        **(rule_body(rule) or {}),
                        "item": item_ref(rule.item),
                        "location": location_ref(rule.location),
                        **_stock(levels.get((rule.item_id, rule.location_id))),
                        "alert": _alert_body(alerts.get((rule.item_id, rule.location_id))),
                    }
                    for rule in found
                ],
            }
        )


def _uuid(value: Any, field: str) -> str:
    import uuid

    try:
        return str(uuid.UUID(str(value)))
    except ValueError:
        raise ValidationError({field: [_("This id isn't valid.")]}) from None


class RuleSerializer(serializers.Serializer[Any]):
    location = serializers.UUIDField()
    reorder_point = serializers.DecimalField(max_digits=24, decimal_places=6)
    reorder_qty = serializers.DecimalField(max_digits=24, decimal_places=6, default=Decimal(0))
    max_level = serializers.DecimalField(
        max_digits=24, decimal_places=6, allow_null=True, required=False, default=None
    )
    use_eoq = serializers.BooleanField(default=False)
    alert_on = serializers.ChoiceField(choices=AlertBasis.choices, default=AlertBasis.ON_HAND)


class ItemRulesSerializer(serializers.Serializer[Any]):
    rules = RuleSerializer(many=True)


def _item(public_id: Any) -> Item:
    found: Item | None = Item.objects.filter(public_id=public_id, deleted_at__isnull=True).first()
    if found is None:
        raise NotFound()
    return found


def item_rules_body(item: Item) -> dict[str, Any]:
    rules = {
        r.location_id: r for r in ReorderRule.objects.filter(item=item, deleted_at__isnull=True)
    }
    levels, alerts = _levels([item.pk]), _open_alerts([item.pk])
    locations = [
        loc
        for loc in Location.objects.filter(deleted_at__isnull=True).order_by("code")
        if loc.status == LocationStatus.ACTIVE or loc.pk in rules
    ]
    return {
        "item": item_ref(item),
        "tracked": item.is_tracked,
        "locations": [
            {
                "location": location_ref(loc),
                "rule": rule_body(rules.get(loc.pk)),
                **_stock(levels.get((item.pk, loc.pk))),
                "alert": _alert_body(alerts.get((item.pk, loc.pk))),
            }
            for loc in locations
        ],
    }


class ItemReorderRulesView(APIView):
    queryset = Item._base_manager.none()  # tenant sweep: rows of Item

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_item_reorder_rules_get",
        summary="An item's reorder rules per location, with stock and open alerts",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(item_rules_body(_item(public_id)))

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_item_reorder_rules_put",
        summary="Replace an item's reorder rules (audited; alerts re-evaluated)",
        request=ItemRulesSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any, public_id: Any) -> Response:
        item = _item(public_id)
        given = ItemRulesSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        wanted = given.validated_data["rules"]
        seen: set[Any] = set()
        for row in wanted:
            if row["location"] in seen:
                raise ValidationError({"rules": [_("Each location can have one rule only.")]})
            seen.add(row["location"])

        def save() -> Response:
            with transaction.atomic():
                existing = {
                    r.location.public_id: r
                    for r in ReorderRule.objects.select_for_update()
                    .filter(item=item, deleted_at__isnull=True)
                    .select_related("location")
                }
                for row in wanted:
                    location = one_location(row["location"])
                    rule = existing.pop(location.public_id, None) or ReorderRule(
                        organisation=current_org(),
                        item=item,
                        location=location,
                        created_by=request.user if request.user.is_authenticated else None,
                    )
                    rule.reorder_point = row["reorder_point"]
                    rule.reorder_qty = row["reorder_qty"]
                    rule.max_level = row.get("max_level")
                    rule.use_eoq = row["use_eoq"]
                    rule.alert_on = row["alert_on"]
                    rule.save()
                    rule_changed(rule)
                for removed in existing.values():
                    removed.soft_delete()
                    rule_changed(removed)
            return Response(item_rules_body(item))

        return guarded(save)


class LowStockAlertListView(APIView):
    queryset = LowStockAlert._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_low_stock_alerts_list",
        summary="Low-stock alerts (open by default)",
        parameters=[
            OpenApiParameter("status", OpenApiTypes.STR, enum=["open", "resolved", "all"]),
            OpenApiParameter("item", OpenApiTypes.UUID),
            OpenApiParameter("location", OpenApiTypes.UUID),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        alerts = LowStockAlert.objects.select_related("item", "item__base_unit", "location")
        counts = dict(
            alerts.order_by()
            .values_list("status")
            .annotate(n=Count("pk"))
            .values_list("status", "n")
        )
        status = params.get("status") or "open"
        if status in AlertStatus.values:
            alerts = alerts.filter(status=status)
        if params.get("item"):
            alerts = alerts.filter(item__public_id=_uuid(params["item"], "item"))
        if params.get("location"):
            alerts = alerts.filter(location=one_location(params["location"]))
        found = list(alerts.order_by("-opened_at", "-pk")[:500])
        return Response(
            {
                "count": len(found),
                "counts": {key: counts.get(key, 0) for key in AlertStatus.values},
                "items_below": LowStockAlert.objects.filter(status=AlertStatus.OPEN)
                .values("item_id")
                .distinct()
                .count(),
                "results": [
                    {
                        **(_alert_body(alert) or {}),
                        "item": item_ref(alert.item),
                        "location": location_ref(alert.location),
                    }
                    for alert in found
                ],
            }
        )


def _supplier_ref(supplier: Any) -> dict[str, Any] | None:
    if supplier is None:
        return None
    return {"id": str(supplier.public_id), "name": supplier.display_name}


def _detail_figure(s: Suggestion, name: str) -> str | None:
    value = getattr(s.eoq_detail, name, None) if s.eoq_detail is not None else None
    return num(value) if value is not None else None


def suggestion_row(s: Suggestion) -> dict[str, Any]:
    return {
        "rule": str(s.rule.public_id),
        "item": item_ref(s.item),
        "location": location_ref(s.location),
        "on_hand": num(s.on_hand),
        "available": num(s.on_hand - s.reserved),
        "on_order": num(s.on_order),
        "reorder_point": num(s.reorder_point),
        "reorder_qty": num(s.reorder_qty),
        "max_level": num(s.max_level) if s.max_level is not None else None,
        "alert_on": s.rule.alert_on,
        "eoq": num(s.eoq) if s.eoq is not None else None,
        "eoq_status": s.eoq_status,
        "eoq_message": s.eoq_message,
        # H-11-T10: the EOQ engine's figures, explanation and the formula versions used.
        "safety_stock": _detail_figure(s, "safety_stock"),
        "eoq_reorder_point": _detail_figure(s, "reorder_point"),
        "formula_versions": s.formula_versions,
        "explanation": s.eoq_detail.explanation() if s.eoq_detail is not None else None,
        "moq": num(s.moq) if s.moq is not None else None,
        "base_qty": num(s.base_qty),
        "qty": num(s.qty),
        "below": s.below,
        "covered": s.covered,
        "supplier": _supplier_ref(s.supplier),
        "unit_cost": f"{s.unit_cost:.4f}" if s.unit_cost is not None else None,
        "amount": money(s.amount),
    }


class SuggestionListView(APIView):
    queryset = ReorderRule._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_reorder_suggestions",
        summary="Reorder suggestions grouped by preferred supplier",
        parameters=[
            OpenApiParameter("location", OpenApiTypes.UUID),
            OpenApiParameter("all", OpenApiTypes.BOOL),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        ref = request.query_params.get("location")
        location = one_location(ref) if ref else None
        found = suggest(current_org(), location=location, include_all=flag(request, "all", False))
        return Response(
            {
                "count": sum(1 for s in found if s.qty > 0),
                "groups": [
                    {
                        "supplier": _supplier_ref(group.supplier),
                        "total": money(group.total),
                        "rows": [suggestion_row(s) for s in group.suggestions],
                    }
                    for group in grouped(found)
                ],
            }
        )


class PickSerializer(serializers.Serializer[Any]):
    rule = serializers.UUIDField()
    qty = serializers.DecimalField(
        max_digits=18, decimal_places=4, required=False, allow_null=True, default=None
    )
    supplier = serializers.UUIDField(required=False, allow_null=True, default=None)


class CreatePosSerializer(serializers.Serializer[Any]):
    lines = PickSerializer(many=True, allow_empty=False)


class CreatePurchaseOrdersView(APIView):
    queryset = ReorderRule._base_manager.none()

    @requires_permission(PO_WRITE.key)
    @requires_feature(PO_WRITE_FEATURE)
    @extend_schema(
        operation_id="inventory_reorder_create_pos",
        summary="Create draft purchase orders from suggestions (one per supplier)",
        request=CreatePosSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from numo9.contacts.models import Contact
        from numo9.purchases.po_api import order_url

        from .purchase_drafts import Pick, create_draft_pos

        require_feature(READ)
        given = CreatePosSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        rows = given.validated_data["lines"]
        rules = {
            r.public_id: r
            for r in ReorderRule.objects.filter(
                public_id__in=[row["rule"] for row in rows], deleted_at__isnull=True
            ).select_related("item", "item__base_unit", "location", "organisation")
        }
        suppliers = {
            c.public_id: c
            for c in Contact.objects.filter(
                public_id__in=[row["supplier"] for row in rows if row["supplier"]],
                deleted_at__isnull=True,
            )
        }
        picks = []
        for number, row in enumerate(rows):
            if row["rule"] not in rules:
                raise ValidationError(
                    {"lines": {str(number): {"rule": [_("That reorder rule doesn't exist.")]}}}
                )
            if row["supplier"] and row["supplier"] not in suppliers:
                raise ValidationError(
                    {"lines": {str(number): {"supplier": [_("That supplier doesn't exist.")]}}}
                )
            picks.append(
                Pick(
                    rules[row["rule"]],
                    row["qty"],
                    suppliers.get(row["supplier"]) if row["supplier"] else None,
                )
            )

        def create() -> Response:
            orders = create_draft_pos(current_org(), request.user, picks)
            return Response(
                {
                    "orders": [
                        {
                            "id": str(order.public_id),
                            "status": order.status,
                            "supplier": _supplier_ref(order.contact),
                            "lines": order.lines.count(),
                            "total": money(order.total),
                            "url": order_url(order),
                        }
                        for order in orders
                    ]
                },
                status=201,
            )

        return guarded(create)


class StockTakeSettingsSerializer(serializers.Serializer[Any]):
    separate_approver = serializers.BooleanField()


class StockTakeSettingsView(APIView):
    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_stock_take_settings_get",
        summary="Stock-take settings (separate approver)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .fefo import tracking_settings

        found = tracking_settings(current_org())
        return Response({"separate_approver": found.stock_take_separate_approver})

    @requires_permission(STOCK_POST.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_stock_take_settings_put",
        summary="Change the stock-take settings (audited)",
        request=StockTakeSettingsSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any) -> Response:
        from .fefo import tracking_settings

        given = StockTakeSettingsSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        found = tracking_settings(current_org())
        found.stock_take_separate_approver = given.validated_data["separate_approver"]
        found.save()
        return Response({"separate_approver": found.stock_take_separate_approver})
