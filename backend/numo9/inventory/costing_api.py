"""Costing APIs (H-05-T12), under ``/api/v1/o/<org>/inventory/``:

- ``costing-settings`` — ``GET`` the setting in force today, the scheduled one, the history (who,
  when), the fiscal-year starts to choose from; ``PUT {method, per_location, effective_from}``
  schedules a change through the fiscal-year change-guard (400 ``{code, detail, field}``).
- ``landed-costs`` — ``GET ?bill=`` the allocations (of a bill); ``POST {bill_line, receipts,
  basis, weights, date}`` applies one (201); ``landed-costs/preview`` — the same body, the split
  without posting; ``landed-costs/receipts?bill_line=&q=`` — the receipts that can take it (the
  bill's supplier's goods receipts first); ``landed-costs/<id>/reverse {reason, date}``.
- ``movements/<id>/cost-explain`` — "Why this cost?" (``numo9.inventory.explain``).

Permissions: ``inventory.stock.view`` to read and preview; ``inventory.stock.post`` to change the
costing or apply / reverse a landed cost (they post journals). Features ``inventory.items.read``
/ ``.write``. A lock date answers 423 with the lock's message.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db.models import Q
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import sources
from .api import READ, WRITE, item_ref, journal_ref, location_ref, money, num
from .costing_settings import change_costing, fiscal_year_start, regime_on, regimes
from .documents_api import guarded
from .explain import explain
from .landed_cost import RECEIPT_TYPES, apply, plan, reverse_allocation
from .models import (
    CostingMethod,
    CostingSettings,
    LandedCostAllocation,
    LandedCostBasis,
    StockMovement,
)
from .permissions import STOCK_POST, STOCK_VIEW


def _today() -> dt.date:
    from numo9.orgsettings.locks import local_date

    org = current_org()
    assert org is not None  # noqa: S101 — org-scoped route
    return local_date(org, dt.datetime.now(dt.UTC))


def _regime_body(method: str, per_location: bool, start: dt.date | None) -> dict[str, Any]:
    return {
        "method": method,
        "method_label": str(CostingMethod(method).label),
        "per_location": per_location,
        "effective_from": start.isoformat() if start else None,
    }


def settings_body() -> dict[str, Any]:
    org = current_org()
    assert org is not None  # noqa: S101 — org-scoped route
    today = _today()
    current = regime_on(org, today)
    scheduled = [r for r in regimes(org) if r.start is not None and r.start > today]
    rows = list(
        CostingSettings.objects.filter(deleted_at__isnull=True)
        .select_related("created_by")
        .order_by("-effective_from")
    )
    this_year = fiscal_year_start(org, today)
    next_year = fiscal_year_start(org, this_year.replace(year=this_year.year + 1))
    latest = StockMovement.objects.order_by("-date").values_list("date", flat=True).first()
    return {
        "current": _regime_body(current.method, current.per_location, current.start),
        "scheduled": [_regime_body(r.method, r.per_location, r.start) for r in scheduled],
        "history": [
            {
                **_regime_body(row.method, row.per_location, row.effective_from),
                "set_by": (row.created_by.get_full_name() or row.created_by.email)
                if row.created_by
                else None,
                "set_at": row.created_at.isoformat(),
                "in_force": row.effective_from <= today,
            }
            for row in rows
        ],
        "fiscal_year_starts": [
            d.isoformat() for d in (this_year, next_year) if latest is None or d > latest
        ],
        "latest_movement": latest.isoformat() if latest else None,
    }


class CostingSettingsSerializer(serializers.Serializer[Any]):
    method = serializers.ChoiceField(choices=CostingMethod.values)
    per_location = serializers.BooleanField(default=False)
    effective_from = serializers.DateField()


class CostingSettingsView(APIView):
    queryset = CostingSettings._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_costing_settings_get",
        summary="Costing method and scope in force, scheduled changes and history",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(settings_body())

    @requires_permission(STOCK_POST.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_costing_settings_put",
        summary="Schedule a costing change (first day of a fiscal year only)",
        request=CostingSettingsSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any) -> Response:
        given = CostingSettingsSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        data = given.validated_data
        organisation = current_org()

        def change() -> Response:
            change_costing(
                organisation,
                method=data["method"],
                per_location=data["per_location"],
                effective_from=data["effective_from"],
                user=request.user,
            )
            return Response(settings_body())

        return guarded(change)


# ---- landed cost ---------------------------------------------------------------------------------


class LandedCostSerializer(serializers.Serializer[Any]):
    bill_line = serializers.UUIDField()
    receipts = serializers.ListField(child=serializers.UUIDField(), allow_empty=True)
    basis = serializers.ChoiceField(choices=LandedCostBasis.values, default=LandedCostBasis.VALUE)
    weights = serializers.DictField(child=serializers.CharField(), required=False)
    date = serializers.DateField(required=False, allow_null=True)


class ReverseSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=300)
    date = serializers.DateField(required=False, allow_null=True)


def _bill_line(public_id: Any) -> Any:
    import uuid

    from numo9.purchases.models import BillLine

    try:
        uuid.UUID(str(public_id))
    except ValueError:
        raise ValidationError({"bill_line": [_("Choose a bill line.")]}) from None
    found = (
        BillLine.objects.filter(public_id=public_id)
        .select_related("document__contact", "account", "item")
        .first()
    )
    if found is None:
        raise NotFound
    return found


def _receipt_ref(movement: StockMovement, described: dict[Any, Any]) -> dict[str, Any]:
    return {
        "id": str(movement.public_id),
        "date": movement.date.isoformat(),
        "item": item_ref(movement.item),
        "location": location_ref(movement.location),
        "qty": num(movement.base_qty),
        "value": money(movement.total_cost),
        "source": described.get((movement.source_type, movement.source_id)),
    }


def plan_body(made: Any) -> dict[str, Any]:
    receipts = [s.receipt for s in made.shares]
    described = sources.describe(receipts, current_org())
    return {
        "bill_line": str(made.bill_line.public_id),
        "basis": made.basis,
        "amount": money(made.amount),
        "date": made.date.isoformat(),
        "to_inventory": money(made.to_inventory),
        "to_cogs": money(made.to_cogs),
        "lines": [
            {
                "receipt": _receipt_ref(s.receipt, described),
                "basis_value": num(s.basis_value),
                "amount": money(s.amount),
                "on_hand_qty": num(s.on_hand_qty),
                "to_inventory": money(s.on_hand),
                "to_cogs": money(s.sold),
            }
            for s in made.shares
        ],
    }


def allocation_body(allocation: LandedCostAllocation) -> dict[str, Any]:
    lines = list(allocation.lines.select_related("receipt__item", "receipt__location"))
    described = sources.describe([line.receipt for line in lines], current_org())
    return {
        "id": str(allocation.public_id),
        "bill_line": str(allocation.bill_line.public_id),
        "basis": allocation.basis,
        "amount": money(allocation.amount),
        "date": allocation.date.isoformat(),
        "status": allocation.status,
        "journal": journal_ref(allocation.journal_entry),
        "reversal_journal": journal_ref(allocation.reversal_entry),
        "to_inventory": money(sum((line.on_hand_amount for line in lines), Decimal(0))),
        "to_cogs": money(sum((line.sold_amount for line in lines), Decimal(0))),
        "lines": [
            {
                "receipt": _receipt_ref(line.receipt, described),
                "basis_value": num(line.basis_value),
                "weight": num(line.weight) if line.weight is not None else None,
                "amount": money(line.amount),
                "on_hand_qty": num(line.on_hand_qty),
                "to_inventory": money(line.on_hand_amount),
                "to_cogs": money(line.sold_amount),
            }
            for line in lines
        ],
    }


def _given(request: Request) -> dict[str, Any]:
    given = LandedCostSerializer(data=request.data)
    given.is_valid(raise_exception=True)
    data = dict(given.validated_data)
    data["receipts"] = [str(r) for r in data["receipts"]]
    return data


class LandedCostListView(APIView):
    queryset = LandedCostAllocation._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_landed_costs_list",
        parameters=[OpenApiParameter("bill", OpenApiTypes.UUID)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = LandedCostAllocation.objects.select_related(
            "bill_line", "journal_entry__organisation", "reversal_entry__organisation"
        ).order_by("-pk")
        bill = request.query_params.get("bill")
        if bill:
            rows = rows.filter(bill_line__document__public_id=bill)
        return Response({"results": [allocation_body(a) for a in rows[:200]]})

    @requires_permission(STOCK_POST.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_landed_costs_apply",
        summary="Allocate a bill line's landed cost to receipts and post it",
        request=LandedCostSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 423: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _given(request)
        line = _bill_line(data["bill_line"])

        def run() -> Response:
            made = apply(
                line,
                data["receipts"],
                data["basis"],
                data.get("weights"),
                data.get("date"),
                user=request.user,
            )
            return Response(allocation_body(made), status=201)

        return guarded(run)


class LandedCostPreviewView(APIView):
    queryset = LandedCostAllocation._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_landed_costs_preview",
        summary="The split of a landed cost over receipts, without posting",
        request=LandedCostSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _given(request)
        line = _bill_line(data["bill_line"])
        return guarded(
            lambda: Response(
                plan_body(
                    plan(
                        line, data["receipts"], data["basis"], data.get("weights"), data.get("date")
                    )
                )
            )
        )


class LandedCostReceiptsView(APIView):
    queryset = StockMovement._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_landed_costs_receipts",
        summary="Receipts a bill line's landed cost can go to (the supplier's first)",
        parameters=[
            OpenApiParameter("bill_line", OpenApiTypes.UUID, required=True),
            OpenApiParameter("q", str),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        line = _bill_line(request.query_params.get("bill_line") or "")
        rows = (
            StockMovement.objects.filter(
                type__in=list(RECEIPT_TYPES), base_qty__gt=0, reversal_of__isnull=True
            )
            .exclude(reversed_by__isnull=False)
            .select_related("item", "location")
            .order_by("-date", "-pk")
        )
        text = (request.query_params.get("q") or "").strip()
        if text:
            rows = rows.filter(
                Q(item__code__icontains=text)
                | Q(item__sku__icontains=text)
                | Q(item__name__icontains=text)
            )
        candidates = list(rows[:200])
        described = sources.describe(candidates, current_org())
        supplier = _supplier_receipts(line, candidates)
        candidates.sort(key=lambda m: (m.pk not in supplier, -m.date.toordinal(), -m.pk))
        return Response(
            {
                "bill_line": str(line.public_id),
                "results": [
                    {**_receipt_ref(m, described), "same_supplier": m.pk in supplier}
                    for m in candidates
                ],
            }
        )


def _supplier_receipts(line: Any, candidates: list[StockMovement]) -> set[int]:
    """The candidates received from the bill's supplier (goods receipts of their orders, bills
    of theirs)."""
    from numo9.purchases.models import Bill, GoodsReceipt

    contact = line.document.contact_id
    receipt_ids = {
        str(x)
        for x in GoodsReceipt.objects.filter(purchase_order__contact_id=contact).values_list(
            "public_id", flat=True
        )
    }
    bill_ids = {
        str(x) for x in Bill.objects.filter(contact_id=contact).values_list("public_id", flat=True)
    }
    return {
        m.pk
        for m in candidates
        if (m.source_type == sources.GOODS_RECEIPT and m.source_id in receipt_ids)
        or (m.source_type == sources.BILL and m.source_id in bill_ids)
    }


class LandedCostReverseView(APIView):
    queryset = LandedCostAllocation._base_manager.none()

    @requires_permission(STOCK_POST.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_landed_costs_reverse",
        request=ReverseSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 423: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        found = LandedCostAllocation.objects.filter(public_id=public_id).first()
        if found is None:
            raise NotFound
        given = ReverseSerializer(data=request.data)
        given.is_valid(raise_exception=True)

        def run() -> Response:
            done = reverse_allocation(
                found,
                request.user,
                reason=given.validated_data["reason"],
                date=given.validated_data.get("date"),
            )
            return Response(allocation_body(done))

        return guarded(run)


# ---- "Why this cost?" ---------------------------------------------------------------------------


class MovementCostExplainView(APIView):
    queryset = StockMovement._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_movements_cost_explain",
        summary="Why this cost? — the average arithmetic or FIFO layers behind a movement's cost",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        movement = (
            StockMovement.objects.filter(public_id=public_id)
            .select_related("item", "location", "organisation")
            .first()
        )
        if movement is None:
            raise NotFound
        return Response(explain(movement))
