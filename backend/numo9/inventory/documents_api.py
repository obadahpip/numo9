"""Stock adjustment, transfer and movement APIs (H-04-T13), under ``/api/v1/o/<org>/inventory/``.

- ``adjustment-reasons`` — ``GET`` the reason picker (seeded on first use, H-04-T04): code,
  label, the account each posts against.
- ``adjustments`` — ``GET`` the list (``?status=`` draft / posted / reversed, ``?q=`` number or
  reference), ``POST`` a draft ``{date, location, reason, reference, notes, lines: [{item, unit,
  quantity (+/−), unit_cost, description, tracking}]}`` (``tracking``: the batches / serial numbers
  of a batch- or serial-tracked item, H-06). ``adjustments/<id>`` — ``GET``, ``PATCH`` a draft
  (lines, when given, replace the draft's; ``version`` checked when sent: 409 on a stale edit),
  ``DELETE`` a draft. ``adjustments/<id>/post`` and ``/reverse`` (``{reason, date}``) — ``POST``.
- ``transfers`` — the same with ``from_location`` / ``to_location`` and positive lines.
- ``movements`` — ``GET`` the read-only movement list: ``?type=``, ``?location=`` (with what is
  inside unless ``include_inside=0``), ``?item=``, ``?from=`` / ``?to=``, ``?source_type=`` +
  ``?source_id=`` (a document's movements), ``?journal=`` (a journal's movements: drill from the
  journal viewer), ``?q=`` (item code / SKU, document or journal number), ``limit`` / ``offset``,
  with counts per type. ``movements/<id>`` — one movement with its source, journal and reversal.

Refusals: stock rules answer ``{"code", "detail"}`` (409 insufficient stock / 400); a **lock date
or closed period answers 423** with the lock's message (``lock.violation`` /
``ledger.period.closed``) and the lock. Features ``inventory.items.read`` / ``.write``;
permissions ``inventory.stock.view`` (read), ``.manage`` (drafts), ``.post`` (post / reverse).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.items.models import Item, Unit
from numo9.ledger.periods import PeriodClosed
from numo9.orgsettings.locks import LockedPeriod
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import sources
from .api import (
    READ,
    WRITE,
    flag,
    item_ref,
    journal_ref,
    location_ref,
    money,
    movement_body,
    movements_query,
    num,
    one_location,
    parse_date,
    scope_locations,
)
from .documents import post_adjustment, post_transfer, reverse_document
from .models import (
    AdjustmentReason,
    InventoryError,
    MovementType,
    StockAdjustment,
    StockAdjustmentLine,
    StockDocumentStatus,
    StockLevel,
    StockMovement,
    StockTransfer,
    StockTransferLine,
)
from .permissions import STOCK_MANAGE, STOCK_POST, STOCK_VIEW
from .reasons import ensure_reasons, reason_account
from .tracking import Tracking

MAX_LIMIT = 500


def locked_response(error: APIException) -> Response:
    """A lock date or closed period: 423 Locked with the message and the lock."""
    body = dict(error.detail) if isinstance(error.detail, dict) else {"detail": str(error.detail)}
    return Response({k: (str(v) if k == "detail" else v) for k, v in body.items()}, status=423)


def guarded(action: Any) -> Response:
    try:
        return action()  # type: ignore[no-any-return]
    except (LockedPeriod, PeriodClosed) as error:
        return locked_response(error)
    except InventoryError as error:
        return error.as_response()  # type: ignore[no-any-return]


def not_draft(message: str, code: str) -> Response:
    response: Response = InventoryError(message, code=code).as_response()
    return response


def reason_body(reason: AdjustmentReason | None) -> dict[str, Any] | None:
    if reason is None:
        return None
    account = reason.account
    return {
        "id": str(reason.public_id),
        "code": reason.code,
        "label": reason.label,
        "is_system": reason.is_system,
        "account": {"id": str(account.public_id), "code": account.code, "name": str(account)}
        if account is not None
        else None,
    }


def _person(user: Any) -> str | None:
    return (getattr(user, "name", "") or getattr(user, "email", "")) if user else None


def _on_hand(item_ids: list[int], location: Any) -> dict[int, Decimal]:
    return {
        lv.item_id: Decimal(lv.qty_on_hand)
        for lv in StockLevel.objects.filter(item_id__in=item_ids, location=location)
    }


def document_body(document: StockAdjustment | StockTransfer) -> dict[str, Any]:
    is_adjustment = isinstance(document, StockAdjustment)
    lines = list(document.lines.select_related("item__base_unit", "entered_unit").all())
    where = document.location if isinstance(document, StockAdjustment) else document.from_location
    held = _on_hand([line.item_id for line in lines], where)
    body: dict[str, Any] = {
        "id": str(document.public_id),
        "kind": "adjustment" if is_adjustment else "transfer",
        "number": document.number,
        "status": document.status,
        "date": document.date.isoformat(),
        "reference": document.reference,
        "notes": document.notes,
        "version": document.version,
        "posted_at": document.posted_at.isoformat() if document.posted_at else None,
        "posted_by": _person(document.posted_by),
        "reversed_at": document.reversed_at.isoformat() if document.reversed_at else None,
        "reversed_by": _person(document.reversed_by),
        "reversal_reason": document.reversal_reason,
        "reversal_date": document.reversal_date.isoformat() if document.reversal_date else None,
        "lines": [
            {
                "id": str(line.public_id),
                "position": line.position,
                "item": {**item_ref(line.item), "tracking_mode": line.item.tracking_mode},
                "unit": {"id": str(line.entered_unit.public_id), "code": line.entered_unit.code}
                if line.entered_unit is not None
                else None,
                "quantity": num(line.quantity),
                "base_qty": num(line.base_qty) if line.base_qty is not None else None,
                "unit_cost": num(line.unit_cost)
                if isinstance(line, StockAdjustmentLine) and line.unit_cost is not None
                else None,
                "description": line.description,
                "tracking": line.tracking or {},
                "on_hand": num(held.get(line.item_id, Decimal(0))),
            }
            for line in lines
        ],
        "movements_url": (
            f"movements?source_type="
            f"{sources.ADJUSTMENT if is_adjustment else sources.TRANSFER}"
            f"&source_id={document.public_id}"
        ),
    }
    if isinstance(document, StockAdjustment):
        body["location"] = location_ref(document.location)
        body["reason"] = reason_body(document.reason)
        body["journal"] = journal_ref(document.journal_entry)
        body["reversal_journal"] = journal_ref(document.reversal_entry)
        body["value"] = money(
            sum(
                (
                    Decimal(m.total_cost)
                    for m in StockMovement.objects.filter(
                        source_type=sources.ADJUSTMENT,
                        source_id=str(document.public_id),
                        reversal_of__isnull=True,
                    )
                ),
                Decimal(0),
            )
        )
    else:
        body["from_location"] = location_ref(document.from_location)
        body["to_location"] = location_ref(document.to_location)
    return body


class LineSerializer(serializers.Serializer[Any]):
    item = serializers.UUIDField()
    unit = serializers.UUIDField(allow_null=True, required=False)
    quantity = serializers.CharField()
    unit_cost = serializers.CharField(allow_null=True, allow_blank=True, required=False)
    description = serializers.CharField(max_length=300, allow_blank=True, required=False)
    #: H-06: batches / serial numbers of a batch- or serial-tracked item (``Tracking`` shape).
    tracking = serializers.JSONField(required=False)


class DocumentSerializer(serializers.Serializer[Any]):
    date = serializers.DateField(required=False)
    reference = serializers.CharField(max_length=100, allow_blank=True, required=False)
    notes = serializers.CharField(allow_blank=True, required=False)
    version = serializers.IntegerField(required=False)
    lines = LineSerializer(many=True, required=False)
    # adjustments
    location = serializers.UUIDField(required=False)
    reason = serializers.UUIDField(allow_null=True, required=False)
    # transfers
    from_location = serializers.UUIDField(required=False)
    to_location = serializers.UUIDField(required=False)


class ReverseSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=500)
    date = serializers.DateField(required=False)


def _decimal(value: Any, field: str) -> Decimal:
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValidationError({field: [_("Enter a number.")]}) from None
    if not number.is_finite():
        raise ValidationError({field: [_("Enter a number.")]})
    return number


def _item(ref: Any) -> Item:
    found: Item | None = Item.objects.filter(public_id=ref, deleted_at__isnull=True).first()
    if found is None or not found.is_tracked:
        raise ValidationError({"lines": [_("Choose a tracked stock item for every line.")]})
    return found


def _unit(ref: Any) -> Unit | None:
    if not ref:
        return None
    found: Unit | None = Unit.objects.filter(public_id=ref, deleted_at__isnull=True).first()
    if found is None:
        raise ValidationError({"lines": [_("This unit doesn't exist.")]})
    return found


def _reason(ref: Any) -> AdjustmentReason | None:
    if not ref:
        return None
    found: AdjustmentReason | None = AdjustmentReason.objects.filter(
        public_id=ref, deleted_at__isnull=True
    ).first()
    if found is None:
        raise ValidationError({"reason": [_("This reason doesn't exist.")]})
    return found


def _tracking(value: Any) -> dict[str, Any]:
    """A line's batches / serial numbers, checked and tidied (H-06); {} when none."""
    parsed = Tracking.parse(value)
    return parsed.as_json() if parsed is not None else {}


def _write_lines(document: Any, rows: list[dict[str, Any]]) -> None:
    adjustment = isinstance(document, StockAdjustment)
    document.lines.all().delete()
    for position, row in enumerate(rows):
        values: dict[str, Any] = {
            "organisation": document.organisation,
            "position": position,
            "item": _item(row["item"]),
            "entered_unit": _unit(row.get("unit")),
            "quantity": _decimal(row["quantity"], "quantity"),
            "description": row.get("description", ""),
            "tracking": _tracking(row.get("tracking")),
        }
        if adjustment:
            cost = row.get("unit_cost")
            values["unit_cost"] = _decimal(cost, "unit_cost") if cost not in (None, "") else None
            line: Any = StockAdjustmentLine(adjustment=document, **values)
        else:
            line = StockTransferLine(transfer=document, **values)
        line.save()


def _save_draft(document: Any, data: dict[str, Any]) -> Any:
    with transaction.atomic():
        if "version" in data and document.pk is not None and data["version"] != document.version:
            raise InventoryError(
                _("Someone else changed this document since you opened it: reload it."),
                code="inventory.document.conflict",
            )
        for field in ("date", "reference", "notes"):
            if field in data:
                setattr(document, field, data[field])
        if isinstance(document, StockAdjustment):
            if "location" in data:
                document.location = one_location(data["location"], active=True)
            if "reason" in data:
                document.reason = _reason(data["reason"])
        else:
            if "from_location" in data:
                document.from_location = one_location(
                    data["from_location"], "from_location", active=True
                )
            if "to_location" in data:
                document.to_location = one_location(data["to_location"], "to_location", active=True)
            if document.from_location_id and document.from_location_id == document.to_location_id:
                raise InventoryError.on(
                    "to_location",
                    _("Choose a destination other than the source."),
                    "inventory.transfer.same_location",
                )
        if document.pk is not None:
            document.version += 1
        document.save()
        if "lines" in data:
            _write_lines(document, data["lines"])
        return document


class _Documents(APIView):
    model: Any = StockAdjustment
    kind = "adjustments"

    def one(self, public_id: Any) -> Any:
        found = (
            self.model.objects.filter(public_id=public_id).select_related(*self.related()).first()
        )
        if found is None:
            raise NotFound
        return found

    def related(self) -> tuple[str, ...]:
        if self.model is StockAdjustment:
            return ("location", "reason__account", "journal_entry", "posted_by", "reversed_by")
        return ("from_location", "to_location", "posted_by", "reversed_by")

    def list_body(self, request: Request) -> Response:
        rows = self.model.objects.select_related(*self.related())
        status = (request.query_params.get("status") or "").strip()
        if status:
            if status not in StockDocumentStatus.values:
                raise ValidationError({"status": [_("Use draft, posted or reversed.")]})
            rows = rows.filter(status=status)
        text = (request.query_params.get("q") or "").strip()
        if text:
            rows = rows.filter(Q(number__icontains=text) | Q(reference__icontains=text))
        counts = dict(self.model.objects.values_list("status").annotate(n=Count("pk")).order_by())
        return Response(
            {
                "results": [document_body(d) for d in rows.order_by("-date", "-pk")[:MAX_LIMIT]],
                "counts": {s: counts.get(s, 0) for s in StockDocumentStatus.values},
            }
        )

    def create(self, request: Request) -> Response:
        incoming = DocumentSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = dict(incoming.validated_data)
        organisation = current_org()
        from .locations import default_location

        if self.model is StockAdjustment:
            made: Any = StockAdjustment(
                organisation=organisation,
                date=data.get("date") or dt.date.today(),
                location=default_location(organisation),
            )
        else:
            if "from_location" not in data or "to_location" not in data:
                raise ValidationError(
                    {"to_location": [_("Choose where the stock goes from and to.")]}
                )
            made = StockTransfer(
                organisation=organisation,
                date=data.get("date") or dt.date.today(),
                from_location=one_location(data["from_location"], "from_location", active=True),
                to_location=one_location(data["to_location"], "to_location", active=True),
            )
        made.created_by = request.user if request.user.is_authenticated else None
        try:
            _save_draft(made, data)
        except InventoryError as error:
            return error.as_response()  # type: ignore[no-any-return]
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response(document_body(made), status=201)

    def update(self, request: Request, public_id: Any) -> Response:
        document = self.one(public_id)
        if document.status != StockDocumentStatus.DRAFT:
            return not_draft(
                _("A posted document can't be edited: reverse it instead."),
                "inventory.document.not_draft",
            )
        incoming = DocumentSerializer(data=request.data, partial=True)
        incoming.is_valid(raise_exception=True)
        try:
            _save_draft(document, dict(incoming.validated_data))
        except InventoryError as error:
            return error.as_response()  # type: ignore[no-any-return]
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response(document_body(document))


def _documents_view(model: Any, kind: str, label: str, prefix: str) -> tuple[type[APIView], ...]:
    """The list, detail, post and reverse views of one document model."""

    class ListView(_Documents):
        queryset = model._base_manager.none()

        @requires_permission(STOCK_VIEW.key)
        @requires_feature(READ)
        @extend_schema(
            operation_id=f"inventory_{kind}_list",
            summary=f"Stock {label}s",
            parameters=[OpenApiParameter("status", str), OpenApiParameter("q", str)],
            responses={200: OpenApiTypes.OBJECT},
        )
        def get(self, request: Request, org: Any) -> Response:
            return self.list_body(request)

        @requires_permission(STOCK_MANAGE.key)
        @requires_feature(WRITE)
        @extend_schema(
            operation_id=f"inventory_{kind}_create",
            summary=f"Save a draft {label}",
            request=DocumentSerializer,
            responses={201: OpenApiTypes.OBJECT},
        )
        def post(self, request: Request, org: Any) -> Response:
            return self.create(request)

    class DetailView(_Documents):
        queryset = model._base_manager.none()

        @requires_permission(STOCK_VIEW.key)
        @requires_feature(READ)
        @extend_schema(operation_id=f"inventory_{kind}_get", responses={200: OpenApiTypes.OBJECT})
        def get(self, request: Request, org: Any, public_id: Any) -> Response:
            return Response(document_body(self.one(public_id)))

        @requires_permission(STOCK_MANAGE.key)
        @requires_feature(WRITE)
        @extend_schema(
            operation_id=f"inventory_{kind}_update",
            summary=f"Edit a draft {label}",
            request=DocumentSerializer,
            responses={200: OpenApiTypes.OBJECT},
        )
        def patch(self, request: Request, org: Any, public_id: Any) -> Response:
            return self.update(request, public_id)

        @requires_permission(STOCK_MANAGE.key)
        @requires_feature(WRITE)
        @extend_schema(operation_id=f"inventory_{kind}_delete", responses={204: None})
        def delete(self, request: Request, org: Any, public_id: Any) -> Response:
            document = self.one(public_id)
            if document.status != StockDocumentStatus.DRAFT:
                return not_draft(
                    _("A posted document can't be deleted: reverse it instead."),
                    "inventory.document.not_draft",
                )
            document.delete()
            return Response(status=204)

    class PostView(_Documents):
        queryset = model._base_manager.none()

        @requires_permission(STOCK_POST.key)
        @requires_feature(WRITE)
        @extend_schema(
            operation_id=f"inventory_{kind}_post",
            summary=f"Post a draft {label}: movements and journal (423 on a locked date)",
            request=None,
            responses={
                200: OpenApiTypes.OBJECT,
                409: OpenApiTypes.OBJECT,
                423: OpenApiTypes.OBJECT,
            },
        )
        def post(self, request: Request, org: Any, public_id: Any) -> Response:
            document = self.one(public_id)
            poster = post_adjustment if model is StockAdjustment else post_transfer
            return guarded(lambda: Response(document_body(poster(document, request.user))))

    class ReverseView(_Documents):
        queryset = model._base_manager.none()

        @requires_permission(STOCK_POST.key)
        @requires_feature(WRITE)
        @extend_schema(
            operation_id=f"inventory_{kind}_reverse",
            summary=f"Reverse a posted {label} (reason required; 423 on a locked date)",
            request=ReverseSerializer,
            responses={200: OpenApiTypes.OBJECT, 423: OpenApiTypes.OBJECT},
        )
        def post(self, request: Request, org: Any, public_id: Any) -> Response:
            document = self.one(public_id)
            incoming = ReverseSerializer(data=request.data)
            incoming.is_valid(raise_exception=True)
            data = incoming.validated_data
            return guarded(
                lambda: Response(
                    document_body(
                        reverse_document(
                            document, request.user, reason=data["reason"], date=data.get("date")
                        )
                    )
                )
            )

    for view in (ListView, DetailView, PostView, ReverseView):
        view.model = model
        view.kind = kind
        view.__name__ = f"{prefix}{view.__name__}"  # the module attribute it is bound to
        view.__qualname__ = view.__name__
    return ListView, DetailView, PostView, ReverseView


(
    AdjustmentListView,
    AdjustmentDetailView,
    AdjustmentPostView,
    AdjustmentReverseView,
) = _documents_view(StockAdjustment, "adjustments", "adjustment", "Adjustment")
(
    TransferListView,
    TransferDetailView,
    TransferPostView,
    TransferReverseView,
) = _documents_view(StockTransfer, "transfers", "transfer", "Transfer")


class ReasonListView(APIView):
    queryset = AdjustmentReason._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_adjustment_reasons_list",
        summary="Adjustment reasons and the account each posts against",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        reasons = [r for r in ensure_reasons(current_org()) if r.is_active]
        out = []
        for reason in reasons:
            body = reason_body(reason)
            if body is not None and body["account"] is None:
                account = reason_account(reason) if reason.account_id is None else None
                if account is not None:
                    body["account"] = {
                        "id": str(account.public_id),
                        "code": account.code,
                        "name": str(account),
                    }
            out.append(body)
        return Response({"results": out})


# ---- movements -----------------------------------------------------------------------------------


class MovementListView(APIView):
    queryset = StockMovement._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_movements_list",
        summary="Stock movements (read-only) with filters and counts per type",
        parameters=[
            OpenApiParameter("type", str, enum=[*MovementType.values, "reversal"]),
            OpenApiParameter("location", OpenApiTypes.UUID),
            OpenApiParameter("include_inside", bool),
            OpenApiParameter("item", OpenApiTypes.UUID),
            OpenApiParameter("from", OpenApiTypes.DATE),
            OpenApiParameter("to", OpenApiTypes.DATE),
            OpenApiParameter("source_type", str),
            OpenApiParameter("source_id", str),
            OpenApiParameter("journal", OpenApiTypes.UUID),
            OpenApiParameter("q", str),
            OpenApiParameter("limit", int),
            OpenApiParameter("offset", int),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        rows = movements_query()
        scope = scope_locations(params.get("location"), flag(request, "include_inside"))
        if scope is not None:
            rows = rows.filter(location__in=scope)
        if params.get("item"):
            rows = rows.filter(item__public_id=self._uuid(params["item"], "item"))
        start, end = parse_date(params.get("from"), "from"), parse_date(params.get("to"), "to")
        if start:
            rows = rows.filter(date__gte=start)
        if end:
            rows = rows.filter(date__lte=end)
        if params.get("source_type"):
            rows = rows.filter(source_type=params["source_type"])
        if params.get("source_id"):
            rows = rows.filter(source_id=params["source_id"])
        if params.get("journal"):
            rows = rows.filter(journal_entry__public_id=self._uuid(params["journal"], "journal"))
        text = (params.get("q") or "").strip()
        if text:
            rows = rows.filter(self._search(text))
        counts: dict[str, int] = dict(rows.values_list("type").annotate(n=Count("pk")).order_by())
        counts["reversal"] = rows.filter(reversal_of__isnull=False).count()
        kind = (params.get("type") or "").strip()
        if kind == "reversal":
            rows = rows.filter(reversal_of__isnull=False)
        elif kind:
            if kind not in MovementType.values:
                raise ValidationError({"type": [_("Unknown movement type.")]})
            rows = rows.filter(type=kind)
        total = rows.count()
        limit = self._int(params.get("limit"), 100, 1, MAX_LIMIT)
        offset = self._int(params.get("offset"), 0, 0, 10**9)
        page = list(rows.order_by("-date", "-pk")[offset : offset + limit])
        described = sources.describe(page, current_org())
        return Response(
            {
                "results": [movement_body(m, described) for m in page],
                "count": total,
                "counts": counts,
                "next_offset": offset + limit if offset + limit < total else None,
            }
        )

    @staticmethod
    def _uuid(value: str, field: str) -> str:
        import uuid

        try:
            return str(uuid.UUID(value))
        except ValueError:
            raise ValidationError({field: [_("Not a valid id.")]}) from None

    @staticmethod
    def _int(raw: Any, default: int, low: int, high: int) -> int:
        try:
            return max(low, min(high, int(raw))) if raw not in (None, "") else default
        except ValueError:
            return default

    @staticmethod
    def _search(text: str) -> Q:
        query = Q(item__code__icontains=text) | Q(item__sku__iexact=text)
        query |= Q(description__icontains=text)
        documents = [
            str(p)
            for model in (StockAdjustment, StockTransfer)
            for p in model.objects.filter(number__iexact=text).values_list("public_id", flat=True)
        ]
        if documents:
            query |= Q(source_id__in=documents)
        digits = "".join(ch for ch in text if ch.isdigit())
        # A journal number: digits, or the journal prefix and digits ("JE-000042").
        if digits and (text.isdigit() or text.upper().startswith("JE")):
            query |= Q(journal_entry__number=int(digits))
        return query


class MovementDetailView(APIView):
    queryset = StockMovement._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="inventory_movements_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        movement = movements_query().filter(public_id=public_id).first()
        if movement is None:
            raise NotFound
        return Response(movement_body(movement, sources.describe([movement], current_org())))
