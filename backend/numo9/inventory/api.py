"""Stock APIs, under ``/api/v1/o/<org>/inventory/``.

Locations and stock (H-03-T08):

- ``locations`` — ``GET`` the tree in display order (parents before children; ``?status=``
  active (default) / archived / all, ``?q=`` code or name), each with its stock summary
  (``on_hand``: units held, ``items_in_stock``); ``POST`` a location (code, name, parent,
  address). ``locations/<id>`` — ``GET``, ``PATCH`` (re-parenting included: drag in the tree).
  ``locations/<id>/archive`` (``new_default`` when it is or holds the default),
  ``/restore`` and ``/make-default`` — ``POST``. Refusals answer ``{"code", "detail"}`` with
  409 (stock held, default needed) or 400.
- ``stock-levels?item=&location=&include_inside=&as_at=&q=`` — the on-hand pivot: the
  locations (columns) and one row per tracked item × location with on hand, reserved, available
  and on order in the item's base unit. With ``as_at`` on hand is the sum of the movements up to
  that date (H-03-T06); reserved and on order are today's.
- ``items/<id>/stock-card?location=&include_inside=&from=&to=&type=`` — the item's tiles
  (on hand, reserved, available, on order, back-ordering), the opening quantity before ``from``,
  one row per movement with the running quantity, its source document and journal (drill
  links), and the closing quantity.

Features ``inventory.items.read`` / ``.write`` (the Inventory product); permissions
``inventory.stock.view`` / ``.manage``. Tenant sweep factories ``inventory.Location`` (generic)
and ``inventory.StockMovement``.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Count, Q, Sum
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.items.models import Item, ItemType
from numo9.rbac.drf import requires_permission
from numo9.sales.models import CreditNote
from numo9.tenancy.context import current_org

from . import sources
from .asof import on_hand_as_of, on_hand_by_item_location
from .locations import archive_location, make_default, restore_location
from .models import (
    InventoryError,
    Location,
    LocationStatus,
    MovementType,
    StockLevel,
    StockMovement,
)
from .permissions import STOCK_MANAGE, STOCK_VIEW

READ = "inventory.items.read"
WRITE = "inventory.items.write"
ZERO = Decimal(0)


def num(value: Any) -> str:
    """6.000000 → "6", 2.500000 → "2.5" (quantities and costs in JSON)."""
    return f"{Decimal(value).normalize():f}" if value is not None else "0"


def money(value: Any) -> str:
    return f"{Decimal(value or 0):.2f}"


def parse_date(value: str | None, field: str) -> dt.date | None:
    if not value:
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise ValidationError({field: [_("Use a date like 2026-11-30.")]}) from None


def location_ref(location: Location | None) -> dict[str, Any] | None:
    if location is None:
        return None
    return {"id": str(location.public_id), "code": location.code, "name": location.name}


def one_location(ref: Any, field: str = "location", *, active: bool = False) -> Location:
    found: Location | None = Location.objects.filter(public_id=ref, deleted_at__isnull=True).first()
    if found is None:
        raise ValidationError({field: [_("This location doesn't exist.")]})
    if active and found.is_archived:
        raise ValidationError(
            {field: [_("%(name)s is archived: choose an active location.") % {"name": found.name}]}
        )
    return found


def scope_locations(ref: Any, include_inside: bool) -> list[Location] | None:
    """The locations a filter covers: one, or one and everything inside it; None = all."""
    if not ref:
        return None
    try:
        location = one_location(ref)
    except (ValidationError, DjangoValidationError):
        raise ValidationError({"location": [_("This location doesn't exist.")]}) from None
    if not include_inside:
        return [location]
    inside = list(Location._base_manager.filter(pk__in=location.descendant_ids()))
    return [location, *inside]


def flag(request: Request, name: str, default: bool = True) -> bool:
    raw = request.query_params.get(name)
    if raw is None:
        return default
    return raw.lower() not in ("0", "false", "no", "off")


def item_ref(item: Any) -> dict[str, Any]:
    base = item.base_unit if item.base_unit_id is not None else None
    return {
        "id": str(item.public_id),
        "code": item.code,
        "name": item.name,
        "sku": item.sku,
        "base_unit": base.code if base is not None else None,
    }


# ---- locations ---------------------------------------------------------------------------------


def _ordered(locations: list[Location]) -> list[Location]:
    """Parents before their children, siblings by code (the tree's display order)."""
    children: dict[int | None, list[Location]] = {}
    ids = {loc.pk for loc in locations}
    for loc in locations:
        parent = loc.parent_id if loc.parent_id in ids else None
        children.setdefault(parent, []).append(loc)
    out: list[Location] = []

    def walk(parent: int | None) -> None:
        for loc in sorted(children.get(parent, []), key=lambda x: x.code.lower()):
            out.append(loc)
            walk(loc.pk)

    walk(None)
    return out


def location_body(
    location: Location, stock: dict[int, dict[str, Any]] | None = None
) -> dict[str, Any]:
    held = (stock or {}).get(location.pk, {})
    parent = location.parent if location.parent_id is not None else None
    return {
        "id": str(location.public_id),
        "code": location.code,
        "name": location.name,
        "parent": str(parent.public_id) if parent is not None else None,
        "depth": location.depth,
        "path": location.path_label(),
        "is_default": location.is_default,
        "status": location.status,
        "address_line1": location.address_line1,
        "address_line2": location.address_line2,
        "city": location.city,
        "province": location.province,
        "postal_code": location.postal_code,
        "country": location.country,
        "on_hand": num(held.get("on_hand") or ZERO),
        "items_in_stock": int(held.get("items") or 0),
    }


def _stock_by_location() -> dict[int, dict[str, Any]]:
    rows = (
        StockLevel.objects.values("location_id")
        .annotate(on_hand=Sum("qty_on_hand"), items=Count("pk", filter=~Q(qty_on_hand=0)))
        .order_by()
    )
    return {int(r["location_id"]): r for r in rows}


class LocationSerializer(serializers.Serializer[Any]):
    code = serializers.CharField(max_length=32, required=False)
    name = serializers.CharField(max_length=120, required=False)
    parent = serializers.UUIDField(allow_null=True, required=False)  # type: ignore[assignment]
    address_line1 = serializers.CharField(max_length=200, allow_blank=True, required=False)
    address_line2 = serializers.CharField(max_length=200, allow_blank=True, required=False)
    city = serializers.CharField(max_length=100, allow_blank=True, required=False)
    province = serializers.CharField(max_length=50, allow_blank=True, required=False)
    postal_code = serializers.CharField(max_length=16, allow_blank=True, required=False)
    country = serializers.CharField(max_length=2, allow_blank=True, required=False)


def _apply_location(location: Location, data: dict[str, Any]) -> Location:
    if "parent" in data:
        location.parent = one_location(data["parent"], "parent") if data["parent"] else None
    for field in (
        "code",
        "name",
        "address_line1",
        "address_line2",
        "city",
        "province",
        "postal_code",
        "country",
    ):
        if field in data:
            setattr(location, field, data[field])
    try:
        location.save()
    except InventoryError as error:
        raise drf_errors(error) from None
    return location


def _one(public_id: Any) -> Location:
    found: Location | None = Location.objects.filter(
        public_id=public_id, deleted_at__isnull=True
    ).first()
    if found is None:
        raise NotFound
    return found


def refused(error: InventoryError) -> Response:
    return error.as_response()  # type: ignore[no-any-return]


class LocationListView(APIView):
    queryset = Location._base_manager.none()  # tenant sweep: rows of Location

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_locations_list",
        summary="The location tree with each location's stock summary",
        parameters=[
            OpenApiParameter("status", str, enum=["active", "archived", "all"]),
            OpenApiParameter("q", str),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = Location.objects.filter(deleted_at__isnull=True).select_related("parent")
        status = (request.query_params.get("status") or "active").strip()
        if status not in ("active", "archived", "all"):
            raise ValidationError({"status": [_("Use active, archived or all.")]})
        everything = list(rows)
        counts = {
            "active": sum(1 for loc in everything if loc.status == LocationStatus.ACTIVE),
            "archived": sum(1 for loc in everything if loc.status == LocationStatus.ARCHIVED),
        }
        shown = everything if status == "all" else [x for x in everything if x.status == status]
        text = (request.query_params.get("q") or "").strip().lower()
        if text:
            shown = [x for x in shown if text in x.code.lower() or text in x.name.lower()]
        stock = _stock_by_location()
        return Response(
            {
                "results": [location_body(loc, stock) for loc in _ordered(shown)],
                "counts": counts,
            }
        )

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_locations_create",
        summary="Add a location (code, name, parent, address)",
        request=LocationSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = LocationSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        location = _apply_location(
            Location(organisation=current_org()), dict(incoming.validated_data)
        )
        return Response(location_body(location), status=201)


class LocationDetailView(APIView):
    queryset = Location._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="inventory_locations_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(location_body(_one(public_id), _stock_by_location()))

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_locations_update",
        summary="Edit a location or move it in the tree (parent)",
        request=LocationSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        incoming = LocationSerializer(data=request.data, partial=True)
        incoming.is_valid(raise_exception=True)
        location = _apply_location(_one(public_id), dict(incoming.validated_data))
        return Response(location_body(location, _stock_by_location()))


class ArchiveSerializer(serializers.Serializer[Any]):
    new_default = serializers.UUIDField(allow_null=True, required=False)


class LocationArchiveView(APIView):
    queryset = Location._base_manager.none()

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_locations_archive",
        summary="Archive a location and what is inside it (only without stock)",
        request=ArchiveSerializer,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        location = _one(public_id)
        incoming = ArchiveSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        ref = incoming.validated_data.get("new_default")
        new_default = one_location(ref, "new_default") if ref else None
        try:
            archive_location(location, new_default)
        except InventoryError as error:
            return refused(error)
        return Response(location_body(location, _stock_by_location()))


class LocationRestoreView(APIView):
    queryset = Location._base_manager.none()

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_locations_restore",
        summary="Make an archived location active again",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        location = _one(public_id)
        try:
            restore_location(location)
        except InventoryError as error:
            return refused(error)
        return Response(location_body(location, _stock_by_location()))


class LocationMakeDefaultView(APIView):
    queryset = Location._base_manager.none()

    @requires_permission(STOCK_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_locations_make_default",
        summary="Make a location the default (new documents start there)",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        location = _one(public_id)
        try:
            make_default(location)
        except InventoryError as error:
            return refused(error)
        return Response(location_body(location, _stock_by_location()))


# ---- stock levels (the on-hand pivot) ----------------------------------------------------------


def _tracked_item(ref: Any) -> Item:
    found: Item | None = (
        Item.objects.filter(public_id=ref, deleted_at__isnull=True)
        .select_related("base_unit")
        .first()
    )
    if found is None:
        raise NotFound
    return found


class StockLevelListView(APIView):
    queryset = StockLevel._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_stock_levels_list",
        summary="On hand, reserved, available and on order per tracked item × location",
        parameters=[
            OpenApiParameter("item", OpenApiTypes.UUID),
            OpenApiParameter("location", OpenApiTypes.UUID),
            OpenApiParameter("include_inside", bool),
            OpenApiParameter("as_at", OpenApiTypes.DATE),
            OpenApiParameter("q", str),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        as_at = parse_date(params.get("as_at"), "as_at")
        scope = scope_locations(params.get("location"), flag(request, "include_inside"))
        items = Item.objects.filter(deleted_at__isnull=True, type=ItemType.TRACKED).select_related(
            "base_unit"
        )
        if params.get("item"):
            try:
                items = items.filter(public_id=params["item"])
            except DjangoValidationError:
                raise ValidationError({"item": [_("This item doesn't exist.")]}) from None
        text = (params.get("q") or "").strip()
        if text:
            items = items.filter(
                Q(code__icontains=text) | Q(name__icontains=text) | Q(sku__iexact=text)
            )
        item_rows = {item.pk: item for item in items.order_by("code")}
        columns = (
            scope
            if scope is not None
            else list(Location.objects.filter(deleted_at__isnull=True, status="active"))
        )
        column_ids = {loc.pk for loc in columns}
        levels = {
            (lv.item_id, lv.location_id): lv
            for lv in StockLevel.objects.filter(
                item_id__in=list(item_rows), location_id__in=list(column_ids)
            )
        }
        if as_at is not None:
            on_hand = on_hand_by_item_location(
                current_org(), as_at, list(item_rows), list(column_ids)
            )
        else:
            on_hand = {key: Decimal(lv.qty_on_hand) for key, lv in levels.items()}
        results = []
        for key in sorted(set(levels) | set(on_hand), key=lambda k: (item_rows[k[0]].code, k[1])):
            item_id, location_id = key
            level = levels.get(key)
            held = on_hand.get(key, ZERO)
            reserved = Decimal(level.qty_reserved) if level is not None else ZERO
            results.append(
                {
                    "item": str(item_rows[item_id].public_id),
                    "location": _public(columns, location_id),
                    "qty_on_hand": num(held),
                    "qty_reserved": num(reserved),
                    "qty_available": num(held - reserved),
                    "qty_on_order": num(level.qty_on_order if level is not None else ZERO),
                }
            )
        return Response(
            {
                "as_at": as_at.isoformat() if as_at else None,
                "locations": [location_body(loc) for loc in _ordered(columns)],
                "items": [
                    {
                        **item_ref(item),
                        "allow_backorder": item.backorder_allowed,
                    }
                    for item in item_rows.values()
                ],
                "results": results,
            }
        )


def _public(locations: list[Location], pk: int) -> str:
    for loc in locations:
        if loc.pk == pk:
            return str(loc.public_id)
    return ""


# ---- stock card --------------------------------------------------------------------------------


def journal_ref(entry: Any) -> dict[str, Any] | None:
    if entry is None:
        return None
    from numo9.ledger.sequence import format_journal_number

    org = current_org()
    return {
        "id": str(entry.public_id),
        "number": format_journal_number(entry.organisation, entry.number),
        "url": f"/o/{org.public_id}/accounting/journals/{entry.public_id}" if org else None,
    }


def movement_body(
    movement: StockMovement, described: dict[tuple[str, str], dict[str, Any]]
) -> dict[str, Any]:
    qty = Decimal(movement.base_qty)
    reversed_by = getattr(movement, "reversed_by", None)
    return {
        "id": str(movement.public_id),
        "date": movement.date.isoformat(),
        "type": movement.type,
        "type_label": str(MovementType(movement.type).label),
        "item": item_ref(movement.item),
        "location": location_ref(movement.location),
        "qty": num(qty),
        "qty_in": num(qty) if qty > 0 else None,
        "qty_out": num(-qty) if qty < 0 else None,
        "unit_cost": num(movement.unit_cost),
        "total_cost": money(movement.total_cost),
        "source": described.get((movement.source_type, movement.source_id)),
        "journal": journal_ref(movement.journal_entry),
        "reversal_of": str(movement.reversal_of.public_id) if movement.reversal_of else None,
        "reversed_by": str(reversed_by.public_id) if reversed_by is not None else None,
        "description": movement.description,
        "created_at": movement.created_at.isoformat(),
        # H-05: where the cost came from; a revaluation names the movement it adjusts.
        "cost_basis": movement.cost_basis,
        "adjusts": str(movement.adjusts.public_id) if movement.adjusts is not None else None,
    }


def movements_query() -> Any:
    return StockMovement.objects.select_related(
        "item__base_unit",
        "location",
        "journal_entry__organisation",
        "reversal_of",
        "reversed_by",
        "adjusts",
    )


class StockCardView(APIView):
    queryset = Item._base_manager.none()

    @requires_permission(STOCK_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_items_stock_card",
        summary="An item's stock card: tiles, opening, movements with running quantity, closing",
        parameters=[
            OpenApiParameter("location", OpenApiTypes.UUID),
            OpenApiParameter("include_inside", bool),
            OpenApiParameter("from", OpenApiTypes.DATE),
            OpenApiParameter("to", OpenApiTypes.DATE),
            OpenApiParameter("type", str, enum=MovementType.values),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        item = _tracked_item(public_id)
        params = request.query_params
        scope = scope_locations(params.get("location"), flag(request, "include_inside"))
        start = parse_date(params.get("from"), "from")
        end = parse_date(params.get("to"), "to")
        if start and end and end < start:
            raise ValidationError({"to": [_("The end date is before the start date.")]})
        kind = (params.get("type") or "").strip()
        if kind and kind not in MovementType.values:
            raise ValidationError({"type": [_("Unknown movement type.")]})
        rows = movements_query().filter(item=item)
        levels = StockLevel.objects.filter(item=item)
        if scope is not None:
            rows = rows.filter(location__in=scope)
            levels = levels.filter(location__in=scope)
        opening = on_hand_as_of(item, start - dt.timedelta(days=1), scope) if start else ZERO
        if start:
            rows = rows.filter(date__gte=start)
        if end:
            rows = rows.filter(date__lte=end)
        movements = list(rows.order_by("date", "pk"))
        described = sources.describe(movements, current_org())
        running = opening
        body: list[dict[str, Any]] = []
        for movement in movements:
            running += Decimal(movement.base_qty)
            if kind and movement.type != kind:
                continue  # the running quantity still counts every movement
            body.append({**movement_body(movement, described), "running": num(running)})
        totals = levels.aggregate(
            on_hand=Sum("qty_on_hand"), reserved=Sum("qty_reserved"), on_order=Sum("qty_on_order")
        )
        on_hand, reserved = totals["on_hand"] or ZERO, totals["reserved"] or ZERO
        return Response(
            {
                "item": {**item_ref(item), "allow_backorder": item.backorder_allowed},
                "tiles": {
                    "on_hand": num(on_hand),
                    "reserved": num(reserved),
                    "available": num(on_hand - reserved),
                    "on_order": num(totals["on_order"] or ZERO),
                },
                "opening": num(opening),
                "closing": num(running),
                "results": body,
            }
        )


# ---- credit-note returns (H-04-T10) ------------------------------------------------------------


class ReturnLineSerializer(serializers.Serializer[Any]):
    line = serializers.UUIDField()
    location = serializers.UUIDField(allow_null=True)


class ReturnsSerializer(serializers.Serializer[Any]):
    lines = ReturnLineSerializer(many=True)


def _returns_body(note: Any) -> dict[str, Any]:
    from .models import CreditNoteReturn

    held = {
        r.line_id: r
        for r in CreditNoteReturn.objects.filter(line__document=note).select_related("location")
    }
    return {
        "credit_note": str(note.public_id),
        "lines": [
            {
                "line": str(line.public_id),
                "item": item_ref(line.item) if line.item_id is not None else None,
                "tracked": bool(line.item_id is not None and line.item.is_tracked),
                "location": location_ref(held[line.pk].location) if line.pk in held else None,
            }
            for line in note.lines.select_related("item__base_unit").order_by("position", "pk")
        ],
    }


class CreditNoteReturnsView(APIView):
    """``credit-notes/<id>/returns`` — which lines of a credit note return to stock, and where
    (H-04-T10): ``GET``; ``PUT {"lines": [{"line", "location"}]}`` on a draft (``location`` null
    takes the return off). Sales features and invoice permissions (the credit note's own)."""

    queryset = CreditNote._base_manager.none()  # tenant sweep: rows of CreditNote

    def _note(self, public_id: Any) -> Any:
        found = CreditNote.objects.filter(public_id=public_id).first()
        if found is None:
            raise NotFound
        return found

    @requires_permission("sales.invoices.view")
    @requires_feature("accounting.credit_notes.read")
    @extend_schema(
        operation_id="inventory_credit_note_returns_get", responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(_returns_body(self._note(public_id)))

    @requires_permission("sales.invoices.write")
    @requires_feature("accounting.credit_notes.write")
    @extend_schema(
        operation_id="inventory_credit_note_returns_set",
        summary="Choose the credit-note lines that return to stock and their location",
        request=ReturnsSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any, public_id: Any) -> Response:
        from .sales_hooks import set_returns

        note = self._note(public_id)
        incoming = ReturnsSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        lines = {line.public_id: line for line in note.lines.select_related("item")}
        wanted: dict[Any, Any] = {}
        for row in incoming.validated_data["lines"]:
            line = lines.get(row["line"])
            if line is None:
                raise ValidationError({"lines": [_("A line isn't on this credit note.")]})
            wanted[line] = one_location(row["location"], active=True) if row["location"] else None
        try:
            set_returns(note, wanted)
        except InventoryError as error:
            return refused(error)
        return Response(_returns_body(note))
