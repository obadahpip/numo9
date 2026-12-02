"""Stock-take APIs (H-07-T11), under ``/api/v1/o/<org>/inventory/``.

- ``stock-takes?status=&location=`` — ``GET`` the list (newest first, ``counts`` per status);
  ``POST`` ``{location, blind, notes}`` a draft;
- ``stock-takes/<id>`` — ``GET`` the stock take with its lines (``PATCH`` ``{blind, notes}`` while
  a draft). **Blind count**: while a blind stock take is a draft or counting, the system
  quantities (snapshot) are not sent (``show_system`` false); ``can_approve`` says whether this
  person may approve it (segregation of duties);
- ``stock-takes/<id>/start`` · ``/count`` ``{lines: [{id, counted_qty}]}`` · ``/lines``
  ``{item, qty, batch?, serial?}`` (found, not in the snapshot) · ``/submit``
  ``{zero_uncounted}`` · ``/reopen`` · ``/approve`` · ``/cancel`` — ``POST`` (H-07-T10); each
  answers the stock take;
- ``stock-takes/<id>/sheet`` — ``GET`` the printable count sheet (PDF, Letter, H-07-T16).

Features ``inventory.items.read`` / ``.write``; permissions ``inventory.stock.view`` (read),
``inventory.stock.manage`` (create, start, count, submit, reopen, cancel) and
``inventory.stock.post`` (approve: posts the count adjustment's journal). Refusals answer
``{"code", "detail"}`` with 400, 403 (``inventory.stocktake.same_person``), 409 (status) or 423
(locked period).
"""

from __future__ import annotations

from typing import Any

from django.db.models import Count
from django.http import HttpResponse
from django.utils import translation
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.items.models import Item
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import stocktake as service
from .api import READ, WRITE, item_ref, location_ref, num, one_location
from .documents_api import guarded
from .models import StockTake, StockTakeLine, StockTakeStatus
from .permissions import STOCK_MANAGE, STOCK_POST, STOCK_VIEW


def _who(user: Any) -> str | None:
    return (getattr(user, "name", "") or getattr(user, "email", "")) if user else None


def _when(value: Any) -> str | None:
    return value.isoformat() if value else None


def _qty(value: Any) -> str | None:
    return num(value) if value is not None else None


def show_system(take: StockTake) -> bool:
    """A blind count hides the system quantities until it is submitted."""
    return not (take.blind and take.status in (StockTakeStatus.DRAFT, StockTakeStatus.COUNTING))


def line_body(line: StockTakeLine, system: bool) -> dict[str, Any]:
    return {
        "id": str(line.public_id),
        "position": line.position,
        "item": {
            **item_ref(line.item),
            "barcode": line.item.barcode,
            "tracking_mode": line.item.tracking_mode,
        },
        "batch": {"id": str(line.batch.public_id), "number": line.batch.number}
        if line.batch is not None
        else None,
        "serial": {"id": str(line.serial.public_id), "number": line.serial.number}
        if line.serial is not None
        else None,
        "snapshot_qty": _qty(line.snapshot_qty) if system else None,
        "counted_qty": _qty(line.counted_qty),
        "counted_by": _who(line.counted_by),
        "counted_at": _when(line.counted_at),
        "moved_qty": _qty(line.moved_qty) if system else None,
        "expected_qty": _qty(line.expected_qty) if system else None,
        "variance": _qty(line.variance) if system else None,
    }


def take_row(take: StockTake) -> dict[str, Any]:
    return {
        "id": str(take.public_id),
        "number": take.number,
        "status": take.status,
        "location": location_ref(take.location),
        "blind": take.blind,
        "started_at": _when(take.started_at),
        "submitted_at": _when(take.submitted_at),
        "approved_at": _when(take.approved_at),
        "created_at": _when(take.created_at),
    }


def take_body(take: StockTake, user: Any = None) -> dict[str, Any]:
    system = show_system(take)
    lines = list(
        take.lines.select_related("item", "item__base_unit", "batch", "serial", "counted_by")
    )
    can_approve = take.status == StockTakeStatus.SUBMITTED
    if can_approve:
        try:
            service.check_separate_approver(take, user)
        except service.StockTakeRefused:
            can_approve = False
    adjustment = take.adjustment
    return {
        **take_row(take),
        "notes": take.notes,
        "version": take.version,
        "started_by": _who(take.started_by),
        "submitted_by": _who(take.submitted_by),
        "approved_by": _who(take.approved_by),
        "cancelled_at": _when(take.cancelled_at),
        "adjustment": {"id": str(adjustment.public_id), "number": adjustment.number}
        if adjustment is not None
        else None,
        "show_system": system,
        "can_approve": can_approve,
        "summary": {
            "lines": len(lines),
            "counted": sum(1 for ln in lines if ln.counted_qty is not None),
            "variances": sum(1 for ln in lines if ln.variance) if system else None,
        },
        "lines": [line_body(line, system) for line in lines],
    }


def _take(public_id: Any) -> StockTake:
    found: StockTake | None = (
        StockTake.objects.filter(public_id=public_id, deleted_at__isnull=True)
        .select_related("location", "organisation", "adjustment")
        .first()
    )
    if found is None:
        raise NotFound()
    return found


def _fresh(take: StockTake, user: Any) -> Response:
    return Response(take_body(_take(take.public_id), user))


class CreateSerializer(serializers.Serializer[Any]):
    location = serializers.UUIDField()
    blind = serializers.BooleanField(default=True)
    notes = serializers.CharField(allow_blank=True, required=False, default="")


class EditSerializer(serializers.Serializer[Any]):
    blind = serializers.BooleanField(required=False)
    notes = serializers.CharField(allow_blank=True, required=False)


class StockTakeListView(APIView):
    queryset = StockTake._base_manager.none()  # tenant sweep: rows of StockTake

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_stock_takes_list",
        summary="Stock takes (newest first)",
        parameters=[
            OpenApiParameter("status", OpenApiTypes.STR),
            OpenApiParameter("location", OpenApiTypes.UUID),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        takes = StockTake.objects.filter(deleted_at__isnull=True).select_related("location")
        counts = dict(
            takes.order_by()
            .values_list("status")
            .annotate(n=Count("pk"))
            .values_list("status", "n")
        )
        status = request.query_params.get("status")
        if status in StockTakeStatus.values:
            takes = takes.filter(status=status)
        if request.query_params.get("location"):
            takes = takes.filter(location=one_location(request.query_params["location"]))
        found = list(takes.order_by("-created_at", "-pk")[:200])
        return Response(
            {
                "count": len(found),
                "counts": {key: counts.get(key, 0) for key in StockTakeStatus.values},
                "results": [take_row(t) for t in found],
            }
        )

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_stock_takes_create",
        summary="Create a draft stock take for a location",
        request=CreateSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        given = CreateSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        data = given.validated_data
        location = one_location(data["location"], active=True)

        def make() -> Response:
            made = service.create(
                current_org(), location, request.user, blind=data["blind"], notes=data["notes"]
            )
            return Response(take_body(_take(made.public_id), request.user), status=201)

        return guarded(make)


class StockTakeDetailView(APIView):
    queryset = StockTake._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_stock_take_get",
        summary="A stock take with its lines",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(take_body(_take(public_id), request.user))

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_stock_take_patch",
        summary="Change a draft stock take (blind count, notes)",
        request=EditSerializer,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        take = _take(public_id)
        given = EditSerializer(data=request.data, partial=True)
        given.is_valid(raise_exception=True)
        data = given.validated_data
        if take.status != StockTakeStatus.DRAFT and "blind" in data:
            refused: Response = service.StockTakeRefused(
                _("Blind count is chosen before the count starts."), "inventory.stocktake.status"
            ).as_response()
            return refused
        for field, value in data.items():
            setattr(take, field, value)
        take.version += 1
        take.save()
        return _fresh(take, request.user)


class CountLineSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    counted_qty = serializers.DecimalField(max_digits=24, decimal_places=6)


class CountSerializer(serializers.Serializer[Any]):
    lines = CountLineSerializer(many=True, allow_empty=False)


class AddLineSerializer(serializers.Serializer[Any]):
    item = serializers.UUIDField()
    qty = serializers.DecimalField(max_digits=24, decimal_places=6)
    batch = serializers.CharField(required=False, allow_blank=True, default="")
    serial = serializers.CharField(required=False, allow_blank=True, default="")


class SubmitSerializer(serializers.Serializer[Any]):
    zero_uncounted = serializers.BooleanField(default=False)


class _StepView(APIView):
    queryset = StockTake._base_manager.none()

    def step(self, take: StockTake, request: Request) -> Any:
        raise NotImplementedError

    def run(self, request: Request, public_id: Any) -> Response:
        take = _take(public_id)

        def act() -> Response:
            self.step(take, request)
            return _fresh(take, request.user)

        return guarded(act)


class StockTakeStartView(_StepView):
    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_stock_take_start",
        summary="Start counting: take the snapshot",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.run(request, public_id)

    def step(self, take: StockTake, request: Request) -> Any:
        return service.start(take, request.user)


class StockTakeCountView(_StepView):
    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_stock_take_count",
        summary="Record counted quantities",
        request=CountSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.run(request, public_id)

    def step(self, take: StockTake, request: Request) -> Any:
        given = CountSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        rows = given.validated_data["lines"]
        lines = {
            ln.public_id: ln
            for ln in StockTakeLine.objects.filter(
                stock_take=take, public_id__in=[r["id"] for r in rows]
            )
        }
        missing = [str(r["id"]) for r in rows if r["id"] not in lines]
        if missing:
            raise ValidationError(
                {"lines": {m: [_("That line isn't on this stock take.")] for m in missing}}
            )
        return service.count(take, request.user, [(lines[r["id"]], r["counted_qty"]) for r in rows])


class StockTakeAddLineView(_StepView):
    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_stock_take_add_line",
        summary="Add a found item, batch or serial not in the snapshot",
        request=AddLineSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.run(request, public_id)

    def step(self, take: StockTake, request: Request) -> Any:
        given = AddLineSerializer(data=request.data)
        given.is_valid(raise_exception=True)
        data = given.validated_data
        item = Item.objects.filter(public_id=data["item"], deleted_at__isnull=True).first()
        if item is None:
            raise ValidationError({"item": [_("That item doesn't exist.")]})
        return service.add_line(
            take,
            request.user,
            item,
            data["qty"],
            batch=data["batch"] or None,
            serial=data["serial"] or None,
        )


class StockTakeSubmitView(_StepView):
    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_stock_take_submit",
        summary="Submit the count: expected and variances computed",
        request=SubmitSerializer,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.run(request, public_id)

    def step(self, take: StockTake, request: Request) -> Any:
        given = SubmitSerializer(data=request.data or {})
        given.is_valid(raise_exception=True)
        return service.submit(
            take, request.user, zero_uncounted=given.validated_data["zero_uncounted"]
        )


class StockTakeReopenView(_StepView):
    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_stock_take_reopen",
        summary="Back to counting",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.run(request, public_id)

    def step(self, take: StockTake, request: Request) -> Any:
        return service.reopen(take, request.user)


class StockTakeApproveView(_StepView):
    @requires_permission(STOCK_POST.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_stock_take_approve",
        summary="Approve: post the variances as a stock-count adjustment",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.run(request, public_id)

    def step(self, take: StockTake, request: Request) -> Any:
        return service.approve(take, request.user)


class StockTakeCancelView(_StepView):
    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_stock_take_cancel",
        summary="Cancel the stock take (no stock effect)",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.run(request, public_id)

    def step(self, take: StockTake, request: Request) -> Any:
        return service.cancel(take, request.user)


class StockTakeSheetView(APIView):
    queryset = StockTake._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_stock_take_sheet",
        summary="Printable count sheet (PDF, Letter)",
        responses={(200, "application/pdf"): bytes},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> HttpResponse:
        from .stocktake_pdf import render_sheet, sheet_filename

        take = _take(public_id)
        language = (translation.get_language() or "en-ca").lower()
        response = HttpResponse(render_sheet(take, language), content_type="application/pdf")
        response["Content-Disposition"] = f'inline; filename="{sheet_filename(take)}"'
        response["Cache-Control"] = "private, no-store"
        return response
