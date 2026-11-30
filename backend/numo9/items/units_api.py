"""Units of measure APIs (H-02-T10), under ``/api/v1/o/<org>/inventory/``.

- ``units`` — ``GET`` the catalogue (``?dimension=`` count / mass / volume / length / time,
  ``?q=`` code or name): each unit with its code, name (in the request's language) and
  ``name_i18n``, dimension, system flag, the ``aliases`` the quantity parser reads (so the grid
  parses as the server does), its usage (``in_use``: items and document lines) and the global
  conversions it takes part in; plus ``counts`` per dimension. ``POST`` a unit (code, name_i18n
  or name, dimension).
- ``units/<id>`` — ``GET``, ``PATCH`` (name, dimension, position; a default unit keeps its code),
  ``DELETE``: refused while an item or a document line uses it — **409**
  ``inventory.unit.in_use`` with the message naming the counts (H-02-T09); its conversions go
  with it.
- ``conversions`` — ``GET`` the global conversions, or with ``?item=<id>`` that item's plus the
  global ones (each with ``scope`` item / global); ``POST`` one (``item`` empty: global).
  ``conversions/<id>`` — ``PATCH`` (factor) and ``DELETE``. A factor above zero, 6 decimals; a
  loop with a different factor is refused (``inventory.conversion.loop``).
- ``units/convert?item=&from=&to=&qty=`` — the converter (H-02-T05): ``qty`` as typed ("2 case",
  "24"; a unit in it is the from unit), ``from`` / ``to`` unit ids or codes, ``to`` defaulting to
  the item's base unit. Answers the factor, the path with each step, and the quantity converted
  (rounded to the item's precision, with the residual) — the item editor's live tester. A
  missing path or a loop is a 400 with its rule code and message.

Features ``accounting.items_basic.read`` / ``.write`` (units are on every document, every
package); permissions ``inventory.items.view`` / ``.manage``. Tenant sweep factories
``items.Unit`` and ``items.UnitConversion``.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .guards import UnitInUse, delete_unit, document_line_models
from .models import UNIT_SOURCE_LANGUAGE, Item, Unit, UnitConversion, UnitDimension
from .permissions import ITEMS_MANAGE, ITEMS_VIEW
from .quantities import QuantityError, QuantityParser, aliases_of
from .units import UnitConverter, UnitError, base_quantity

READ = "accounting.items_basic.read"
WRITE = "accounting.items_basic.write"


def _num(value: Any) -> str:
    return f"{Decimal(value).normalize():f}"


def _unit_ref(unit: Unit) -> dict[str, Any]:
    return {"id": str(unit.public_id), "code": unit.code, "name": unit.name}


def _usage() -> tuple[dict[int, int], dict[int, int]]:
    """Live items and document lines per unit id, in one pass."""
    items: dict[int, int] = {}
    for row in Item.objects.filter(deleted_at__isnull=True).values_list(
        "base_unit_id", "purchase_unit_id", "sales_unit_id"
    ):
        for unit_id in {u for u in row if u is not None}:
            items[unit_id] = items.get(unit_id, 0) + 1
    lines: dict[int, int] = {}
    from django.db.models import Count

    for model in document_line_models():
        for unit_id, n in (
            model._base_manager.filter(
                organisation_id=getattr(current_org(), "pk", None),
                entered_unit__isnull=False,
            )
            .values("entered_unit")
            .annotate(n=Count("pk"))
            .values_list("entered_unit", "n")
        ):
            lines[unit_id] = lines.get(unit_id, 0) + n
    return items, lines


def _item_ref(item: Any) -> dict[str, Any] | None:
    if item is None:
        return None
    return {"id": str(item.public_id), "code": item.code, "name": item.name}


def conversion_body(row: UnitConversion) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        "item": _item_ref(row.item),
        "scope": "global" if row.item_id is None else "item",
        "from_unit": _unit_ref(row.from_unit),
        "to_unit": _unit_ref(row.to_unit),
        "factor": _num(row.factor),
        "label": str(row),
    }


def unit_body(
    unit: Unit,
    items: int | None = None,
    lines: int | None = None,
    conversions: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "id": str(unit.public_id),
        "code": unit.code,
        "name": unit.name,
        "name_i18n": unit.name_i18n,
        "dimension": unit.dimension,
        "is_system": unit.is_system,
        "position": unit.position,
        "aliases": aliases_of(unit),
        "in_use": None if items is None else {"items": items, "lines": lines or 0},
        "conversions": conversions or [],
    }


class UnitSerializer(serializers.Serializer[Any]):
    code = serializers.CharField(max_length=16, required=False)
    #: The English name (shortcut for ``name_i18n["en-ca"]``).
    name = serializers.CharField(max_length=80, required=False)
    name_i18n = serializers.DictField(child=serializers.CharField(max_length=80), required=False)
    dimension = serializers.ChoiceField(choices=UnitDimension.choices, required=False)
    position = serializers.IntegerField(min_value=0, max_value=32767, required=False)


def _apply_unit(unit: Unit, data: dict[str, Any]) -> Unit:
    names = dict(unit.name_i18n or {})
    if "name_i18n" in data:
        names.update({str(k).lower(): v for k, v in data["name_i18n"].items()})
    if "name" in data:
        names[UNIT_SOURCE_LANGUAGE] = data["name"]
    unit.name_i18n = names
    for field in ("code", "dimension", "position"):
        if field in data:
            setattr(unit, field, data[field])
    try:
        unit.save()
    except DjangoValidationError as error:
        raise drf_errors(error) from None
    return unit


def _one_unit(public_id: Any) -> Unit:
    found: Unit | None = Unit.objects.filter(public_id=public_id, deleted_at__isnull=True).first()
    if found is None:
        raise NotFound
    return found


class UnitListView(APIView):
    queryset = Unit._base_manager.none()  # tenant sweep: rows of Unit

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_units_list",
        summary="The unit catalogue, with aliases, usage and global conversions",
        parameters=[
            OpenApiParameter("dimension", str, enum=UnitDimension.values),
            OpenApiParameter("q", str),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        units = list(
            Unit.objects.filter(deleted_at__isnull=True).order_by("dimension", "position", "code")
        )
        counts = dict.fromkeys(UnitDimension.values, 0)
        for unit in units:
            counts[unit.dimension] = counts.get(unit.dimension, 0) + 1
        dimension = (request.query_params.get("dimension") or "").strip()
        if dimension:
            if dimension not in UnitDimension.values:
                raise ValidationError(
                    {"dimension": [_("Use count, mass, volume, length or time.")]}
                )
            units = [u for u in units if u.dimension == dimension]
        text = (request.query_params.get("q") or "").strip().lower()
        if text:
            units = [
                u
                for u in units
                if text in u.code.lower()
                or any(text in str(n).lower() for n in (u.name_i18n or {}).values())
            ]
        items, lines = _usage()
        conversions: dict[int, list[str]] = {}
        for row in UnitConversion.objects.filter(
            deleted_at__isnull=True, item__isnull=True
        ).select_related("from_unit", "to_unit"):
            for unit_id in (row.from_unit_id, row.to_unit_id):
                conversions.setdefault(unit_id, []).append(str(row))
        return Response(
            {
                "results": [
                    unit_body(u, items.get(u.pk, 0), lines.get(u.pk, 0), conversions.get(u.pk))
                    for u in units
                ],
                "counts": counts,
                "count": sum(counts.values()),
            }
        )

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_units_create",
        summary="Add a unit (code, name, dimension)",
        request=UnitSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = UnitSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = dict(incoming.validated_data)
        if not (data.get("code") or "").strip():
            raise ValidationError({"code": [_("Give the unit a code, e.g. plt.")]})
        unit = _apply_unit(Unit(organisation=current_org()), data)
        return Response(unit_body(unit, 0, 0), status=201)


class UnitDetailView(APIView):
    queryset = Unit._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="inventory_units_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        unit = _one_unit(public_id)
        items, lines = _usage()
        return Response(unit_body(unit, items.get(unit.pk, 0), lines.get(unit.pk, 0)))

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_units_update",
        summary="Rename a unit or change its dimension (a default unit keeps its code)",
        request=UnitSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        incoming = UnitSerializer(data=request.data, partial=True)
        incoming.is_valid(raise_exception=True)
        unit = _apply_unit(_one_unit(public_id), dict(incoming.validated_data))
        items, lines = _usage()
        return Response(unit_body(unit, items.get(unit.pk, 0), lines.get(unit.pk, 0)))

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_units_delete",
        summary="Delete a unit nobody uses (409 while an item or a document line uses it)",
        responses={204: None, 409: OpenApiTypes.OBJECT},
    )
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        unit = _one_unit(public_id)
        try:
            delete_unit(unit)
        except UnitInUse as in_use:
            return Response(
                {
                    "code": in_use.code,
                    "detail": in_use.message,
                    "items": in_use.items,
                    "lines": in_use.lines,
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response(status=204)


# ---- conversions --------------------------------------------------------------------------------


class ConversionSerializer(serializers.Serializer[Any]):
    item = serializers.UUIDField(allow_null=True, required=False)
    from_unit = serializers.UUIDField(required=False)
    to_unit = serializers.UUIDField(required=False)
    # A string keeps the exact decimal the person typed; the model checks precision and sign.
    factor = serializers.DecimalField(max_digits=30, decimal_places=12, required=False)


def _item(ref: Any, field: str = "item") -> Item | None:
    if not ref:
        return None
    found: Item | None = Item.objects.filter(public_id=ref, deleted_at__isnull=True).first()
    if found is None:
        raise ValidationError({field: [_("This item doesn't exist.")]})
    return found


def _unit_field(ref: Any, field: str) -> Unit:
    found: Unit | None = Unit.objects.filter(public_id=ref, deleted_at__isnull=True).first()
    if found is None:
        raise ValidationError({field: [_("This unit doesn't exist.")]})
    return found


def _one_conversion(public_id: Any) -> UnitConversion:
    found: UnitConversion | None = (
        UnitConversion.objects.filter(public_id=public_id, deleted_at__isnull=True)
        .select_related("item", "from_unit", "to_unit")
        .first()
    )
    if found is None:
        raise NotFound
    return found


def _saved(row: UnitConversion) -> UnitConversion:
    try:
        row.save()
    except DjangoValidationError as error:
        raise drf_errors(error) from None
    return row


class ConversionListView(APIView):
    queryset = UnitConversion._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_conversions_list",
        summary="Global conversions, or an item's conversions with the global ones",
        parameters=[OpenApiParameter("item", str)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        item = _item(request.query_params.get("item"))
        rows = UnitConversion.objects.filter(deleted_at__isnull=True).select_related(
            "item", "from_unit", "to_unit"
        )
        rows = (
            rows.filter(Q(item__isnull=True) | Q(item=item))
            if item
            else rows.filter(item__isnull=True)
        )
        ordered = sorted(rows, key=lambda r: (r.item_id is None, r.pk))
        return Response({"results": [conversion_body(r) for r in ordered]})

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_conversions_create",
        summary="Add a conversion: 1 from-unit = factor to-units, for an item or all items",
        request=ConversionSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = ConversionSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = dict(incoming.validated_data)
        missing = {
            field: [_("Choose a unit.") if field != "factor" else _("Enter a factor above zero.")]
            for field in ("from_unit", "to_unit", "factor")
            if data.get(field) is None
        }
        if missing:
            raise ValidationError(missing)
        row = UnitConversion(
            organisation=current_org(),
            item=_item(data.get("item")),
            from_unit=_unit_field(data["from_unit"], "from_unit"),
            to_unit=_unit_field(data["to_unit"], "to_unit"),
            factor=data["factor"],
        )
        return Response(conversion_body(_saved(row)), status=201)


class ConversionDetailView(APIView):
    queryset = UnitConversion._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="inventory_conversions_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(conversion_body(_one_conversion(public_id)))

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="inventory_conversions_update",
        summary="Change a conversion's factor",
        request=ConversionSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        incoming = ConversionSerializer(data=request.data, partial=True)
        incoming.is_valid(raise_exception=True)
        data = dict(incoming.validated_data)
        row = _one_conversion(public_id)
        if "factor" in data:
            row.factor = data["factor"]
        for field in ("from_unit", "to_unit"):
            if field in data:
                setattr(row, field, _unit_field(data[field], field))
        return Response(conversion_body(_saved(row)))

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="inventory_conversions_delete", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        _one_conversion(public_id).soft_delete()
        return Response(status=204)


# ---- the converter ------------------------------------------------------------------------------


def _unit_param(parser: QuantityParser, ref: str, field: str) -> Unit:
    import uuid

    ref = ref.strip()
    try:
        return _unit_field(uuid.UUID(ref), field)
    except ValueError:
        found = parser.find_unit(ref)
        if found is None:
            raise ValidationError({field: [_("This unit doesn't exist.")]}) from None
        return found  # type: ignore[no-any-return]


class UnitConvertView(APIView):
    queryset = Unit._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="inventory_units_convert",
        summary="Convert a quantity between two units for an item (factor, path, result)",
        parameters=[
            OpenApiParameter("item", str),
            OpenApiParameter("from", str, description="Unit id or code (or in qty: '2 box')"),
            OpenApiParameter("to", str, description="Unit id or code; default the base unit"),
            OpenApiParameter("qty", str, description="Quantity as typed: '2 case', '24'"),
        ],
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        organisation = current_org()
        item = _item(params.get("item"))
        parser = QuantityParser.for_organisation(organisation)
        try:
            parsed = parser.parse(params.get("qty") or "1")
        except QuantityError as error:
            raise ValidationError(
                {"qty": [serializers.ErrorDetail(error.message, code=error.code)]}
            ) from None
        source = parsed.unit
        if params.get("from"):
            source = _unit_param(parser, params["from"], "from")
        if source is None:
            raise ValidationError({"from": [_("Choose the unit to convert from.")]})
        if params.get("to"):
            target = _unit_param(parser, params["to"], "to")
        elif item is not None and item.base_unit is not None:
            target = item.base_unit
        else:
            raise ValidationError({"to": [_("Choose the unit to convert to.")]})
        try:
            found = UnitConverter(organisation, item).convert(source, target)
        except UnitError as error:
            return Response(
                {"code": error.code, "detail": error.message}, status=status.HTTP_400_BAD_REQUEST
            )
        places = item.quantity_precision if item is not None else 6
        result, residual = base_quantity(parsed.quantity, found.ratio, places)
        return Response(
            {
                "quantity": _num(parsed.quantity),
                "from": _unit_ref(source),
                "to": _unit_ref(target),
                "factor": _num(found.factor),
                "result": _num(result),
                "residual": _num(residual),
                "path": found.path_codes,
                "steps": [
                    {
                        "from": step.source.code,
                        "to": step.target.code,
                        "factor": _num(step.factor),
                        "scope": "item" if step.item_specific else "global",
                    }
                    for step in found.steps
                ],
                "text": f"{_num(parsed.quantity)} {source.code} = {_num(result)} {target.code}",
            }
        )
