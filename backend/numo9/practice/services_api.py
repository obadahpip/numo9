"""Service catalogue API (O-01-T07), under ``/api/v1/practice/``.

- ``GET  services?practice=…`` — the practice's services: ``q`` (name, code, description),
  ``category`` (id, or ``none``), ``archived`` (``false`` default / ``true`` / ``all``),
  ``portal_visible`` (``true`` / ``false``); each with its price today and next price; plus
  ``archived_count`` (the "Show archived (n)" toggle);
- ``POST services`` — create (``practice``, fields, ``price``, optional ``price_from``; ``code``
  suggested when omitted) → 201 with ``warnings`` (``practice.service.not_registered``,
  ``practice.service.duplicate_name``);
- ``GET / PATCH / DELETE services/<id>`` — read, change fields (never prices), delete (a service
  still used answers 409 ``practice.service.in_use`` with ``count`` — archive it instead);
- ``POST / DELETE services/<id>/archive`` — archive / undo archive;
- ``GET / POST services/<id>/prices`` and ``DELETE services/<id>/prices/<price id>`` — the dated
  price schedule: schedule a price from today or later, withdraw a future one;
- ``GET services/<id>/history`` — the audit trail of the service and its prices, each event with
  its field diffs (old / new), newest first (O-01-T08);
- ``POST services/starter`` — add the starter set (five Canadian services, idempotent: only the
  ones the practice doesn't have yet; O-01-T09);
- ``GET / POST service-categories`` — the practice's categories;
- ``GET services/tax-codes?practice=…`` — what the tax code picker offers (the picker's shape:
  id, code, name, side, type, effective dates): the sales codes in force today in the practice's
  billing organisation, or only ``sales.out_of_scope`` with ``registered: false`` when it has no
  GST/HST registration.

Who: reading needs ``practice.services.view`` (every practice role); every change needs
``practice.services.manage`` (practice admins). Not a member of the practice, or another
practice's service → 404. Feature keys ``practice.services.read`` / ``.write`` — the free
Practice set, always included for practices (O-01-T06).
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from django.core.exceptions import ValidationError
from django.db.models import Q, QuerySet
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.rbac.drf import AUTHENTICATED, checks_practice_permission, requires_permission
from numo9.tenancy.context import practice_context
from numo9.tenancy.models import Practice

from . import catalogue
from .api_common import Conflict, Refused, data, owned, practice_for, refused
from .deliverables import SCHEMA
from .models import BillingType, Service, ServiceCategory, ServicePrice
from .permissions import SERVICES_MANAGE, SERVICES_VIEW
from .settings import billing_organisation

READ = "practice.services.read"
WRITE = "practice.services.write"
FEATURES = {"GET": READ, "POST": WRITE, "PATCH": WRITE, "PUT": WRITE, "DELETE": WRITE}
PRACTICE_PARAM = OpenApiParameter("practice", OpenApiTypes.UUID)


# ---- serializers --------------------------------------------------------------------------------


class PracticeServicePriceSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    currency = serializers.CharField()
    effective_from = serializers.DateField()
    effective_to = serializers.DateField(allow_null=True)


class PracticeServiceCategoryRefSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    name = serializers.CharField()


class PracticeServiceSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    name = serializers.CharField()
    code = serializers.CharField()
    description = serializers.CharField()
    category = PracticeServiceCategoryRefSerializer(allow_null=True)
    billing_type = serializers.ChoiceField(choices=BillingType.choices)
    billing_type_label = serializers.CharField()
    unit_label = serializers.CharField()
    default_tax_code = serializers.CharField()
    portal_visible = serializers.BooleanField()
    deliverables = serializers.JSONField()
    request_template = serializers.UUIDField(allow_null=True)
    archived = serializers.BooleanField()
    archived_at = serializers.DateTimeField(allow_null=True)
    price_today = PracticeServicePriceSerializer(allow_null=True)
    next_price = PracticeServicePriceSerializer(allow_null=True)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class PracticeServiceSavedSerializer(PracticeServiceSerializer):
    warnings = serializers.ListField(child=serializers.CharField())


class PracticeServiceListSerializer(serializers.Serializer[Any]):
    practice = serializers.UUIDField()
    count = serializers.IntegerField()
    archived_count = serializers.IntegerField()
    services = PracticeServiceSerializer(many=True)


class PracticeServiceWriteSerializer(serializers.Serializer[Any]):
    practice = serializers.UUIDField(required=False)
    name = serializers.CharField(max_length=120, allow_blank=True, required=False)
    code = serializers.CharField(max_length=20, allow_blank=True, required=False)
    description = serializers.CharField(max_length=1000, allow_blank=True, required=False)
    category = serializers.UUIDField(allow_null=True, required=False)
    billing_type = serializers.ChoiceField(choices=BillingType.choices, required=False)
    unit_label = serializers.CharField(max_length=40, allow_blank=True, required=False)
    default_tax_code = serializers.CharField(max_length=60, required=False)
    portal_visible = serializers.BooleanField(required=False)
    deliverables = serializers.JSONField(
        required=False, help_text=f"Checklist items; JSON schema: {SCHEMA}"
    )
    request_template = serializers.UUIDField(
        allow_null=True,
        required=False,
        help_text="Document request template sent when an engagement starts (O-03-T12).",
    )


class PracticeServiceCreateSerializer(PracticeServiceWriteSerializer):
    price = serializers.CharField(help_text="0.00 or more; '1,234.50' accepted.")
    price_from = serializers.DateField(required=False)


class PracticePriceWriteSerializer(serializers.Serializer[Any]):
    amount = serializers.CharField()
    effective_from = serializers.DateField(required=False)


class PracticePriceListSerializer(serializers.Serializer[Any]):
    prices = PracticeServicePriceSerializer(many=True)


class PracticeCategorySerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    name = serializers.CharField()
    service_count = serializers.IntegerField()


class PracticeCategoryListSerializer(serializers.Serializer[Any]):
    categories = PracticeCategorySerializer(many=True)


class PracticeCategoryWriteSerializer(serializers.Serializer[Any]):
    practice = serializers.UUIDField(required=False)
    name = serializers.CharField(max_length=80)


class PracticeTaxCodeSerializer(serializers.Serializer[Any]):
    id = serializers.CharField()
    code = serializers.CharField()
    name = serializers.CharField()
    side = serializers.CharField()
    type = serializers.CharField()
    effective_from = serializers.DateField()
    effective_to = serializers.DateField(allow_null=True)


class PracticeTaxCodesSerializer(serializers.Serializer[Any]):
    registered = serializers.BooleanField()
    billing_organisation = PracticeServiceCategoryRefSerializer(allow_null=True)
    codes = PracticeTaxCodeSerializer(many=True)


# ---- presentation -------------------------------------------------------------------------------


def present_price(price: ServicePrice | None) -> dict[str, Any] | None:
    if price is None:
        return None
    return {
        "id": price.public_id,
        "amount": f"{price.amount:.2f}",
        "currency": price.currency,
        "effective_from": price.effective_from,
        "effective_to": price.effective_to,
    }


def present_service(service: Service, day: dt.date | None = None) -> dict[str, Any]:
    day = day or catalogue.today()
    category = service.category
    return {
        "id": service.public_id,
        "name": service.name,
        "code": service.code,
        "description": service.description,
        "category": {"id": category.public_id, "name": category.name} if category else None,
        "billing_type": service.billing_type,
        "billing_type_label": str(BillingType(service.billing_type).label),
        "unit_label": service.unit_label,
        "default_tax_code": service.default_tax_code,
        "portal_visible": service.portal_visible,
        "deliverables": service.deliverables,
        "request_template": (
            str(service.request_template.public_id) if service.request_template else None
        ),
        "archived": service.archived_at is not None,
        "archived_at": service.archived_at,
        "price_today": present_price(catalogue.price_on(service, day)),
        "next_price": present_price(catalogue.next_price(service, day)),
        "created_at": service.created_at,
        "updated_at": service.updated_at,
    }


def _saved(saved: catalogue.Saved, code: int = status.HTTP_200_OK) -> Response:
    saved.service.refresh_from_db()
    return Response({**present_service(saved.service), "warnings": saved.warnings}, status=code)


# ---- helpers ------------------------------------------------------------------------------------


def _services(practice: Practice) -> QuerySet[Service]:
    return Service.objects.for_practice(practice).filter(deleted_at__isnull=True)


def _category(practice: Practice, value: Any) -> ServiceCategory | None:
    if value in (None, ""):
        return None
    found: ServiceCategory | None = (
        ServiceCategory.objects.for_practice(practice)
        .filter(public_id=value, deleted_at__isnull=True)
        .first()
    )
    if found is None:
        raise Refused(
            str(_category_message()), "practice.category", "category"
        )  # never another practice's
    return found


def _category_message() -> str:
    from django.utils.translation import gettext as _

    return _("Choose one of the practice's categories.")


def _out_of_scope() -> str:
    from django.utils.translation import gettext as _

    return _("Out of scope (not GST/HST-registered)")


def _flag(value: str | None) -> bool | None:
    if value in (None, ""):
        return None
    return value.lower() in ("1", "true", "yes")


def _service(request: Request, service_id: uuid.UUID, permission: Any) -> Service:
    return owned(Service, service_id, request, permission)


# ---- views --------------------------------------------------------------------------------------


class ServiceListView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.services.view in the practice (checked here)
    @checks_practice_permission(SERVICES_VIEW.key)
    @extend_schema(
        operation_id="practice_services_list",
        summary="The practice's services",
        parameters=[
            PRACTICE_PARAM,
            OpenApiParameter("q", str),
            OpenApiParameter("category", str),
            OpenApiParameter("archived", str, enum=["false", "true", "all"]),
            OpenApiParameter("portal_visible", bool),
        ],
        responses=PracticeServiceListSerializer,
    )
    def get(self, request: Request) -> Response:
        practice = practice_for(request, SERVICES_VIEW)
        rows = _services(practice).select_related("category")
        archived_count = rows.filter(archived_at__isnull=False).count()
        archived = (request.query_params.get("archived") or "false").lower()
        if archived == "true":
            rows = rows.filter(archived_at__isnull=False)
        elif archived != "all":
            rows = rows.filter(archived_at__isnull=True)
        query = " ".join((request.query_params.get("q") or "").split())
        if query:
            rows = rows.filter(
                Q(name__icontains=query)
                | Q(code__icontains=query)
                | Q(description__icontains=query)
            )
        category = request.query_params.get("category")
        if category == "none":
            rows = rows.filter(category__isnull=True)
        elif category:
            rows = rows.filter(category=_category(practice, category))
        visible = _flag(request.query_params.get("portal_visible"))
        if visible is not None:
            rows = rows.filter(portal_visible=visible)
        day = catalogue.today()
        services = [present_service(s, day) for s in rows.order_by("name", "code")]
        return Response(
            {
                "practice": practice.public_id,
                "count": len(services),
                "archived_count": archived_count,
                "services": services,
            }
        )

    @requires_permission(AUTHENTICATED)  # practice.services.manage (checked here)
    @checks_practice_permission(SERVICES_MANAGE.key)
    @extend_schema(
        operation_id="practice_services_create",
        summary="Add a service with its first price",
        request=PracticeServiceCreateSerializer,
        responses={201: PracticeServiceSavedSerializer},
    )
    def post(self, request: Request) -> Response:
        practice = practice_for(request, SERVICES_MANAGE)  # 404 / 403 before any 400
        payload = PracticeServiceCreateSerializer(data=data(request))
        payload.is_valid(raise_exception=True)
        values = dict(payload.validated_data)
        values.pop("practice", None)
        price = values.pop("price")
        price_from = values.pop("price_from", None)
        values["category"] = _category(practice, values.get("category"))
        if not values.get("code"):
            values["code"] = catalogue.suggest_code(practice)
        with refused():
            saved = catalogue.create_service(
                practice, user=request.user, price=price, price_from=price_from, **values
            )
        return _saved(saved, status.HTTP_201_CREATED)


class ServiceDetailView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.services.view (checked here)
    @checks_practice_permission(SERVICES_VIEW.key)
    @extend_schema(
        operation_id="practice_services_detail",
        summary="One service",
        responses=PracticeServiceSerializer,
    )
    def get(self, request: Request, service_id: uuid.UUID) -> Response:
        return Response(present_service(_service(request, service_id, SERVICES_VIEW)))

    @requires_permission(AUTHENTICATED)  # practice.services.manage (checked here)
    @checks_practice_permission(SERVICES_MANAGE.key)
    @extend_schema(
        operation_id="practice_services_update",
        summary="Change a service's fields (prices have their own endpoint)",
        request=PracticeServiceWriteSerializer,
        responses=PracticeServiceSavedSerializer,
    )
    def patch(self, request: Request, service_id: uuid.UUID) -> Response:
        service = _service(request, service_id, SERVICES_MANAGE)
        payload = PracticeServiceWriteSerializer(data=data(request), partial=True)
        payload.is_valid(raise_exception=True)
        changes = dict(payload.validated_data)
        changes.pop("practice", None)
        if "category" in changes:
            changes["category"] = _category(service.practice, changes["category"])
        with refused():
            saved = catalogue.update_service(service, user=request.user, **changes)
        return _saved(saved)

    @requires_permission(AUTHENTICATED)  # practice.services.manage (checked here)
    @checks_practice_permission(SERVICES_MANAGE.key)
    @extend_schema(
        operation_id="practice_services_delete",
        summary="Delete an unused service (a used one answers 409: archive it instead)",
        responses={204: None},
    )
    def delete(self, request: Request, service_id: uuid.UUID) -> Response:
        service = _service(request, service_id, SERVICES_MANAGE)
        try:
            catalogue.delete_service(service)
        except ValidationError as error:  # practice.service.in_use: archive it instead
            raise Conflict(
                error.messages[0], error.code or "invalid", count=(error.params or {}).get("count")
            ) from None
        return Response(status=status.HTTP_204_NO_CONTENT)


class ServiceArchiveView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.services.manage (checked here)
    @checks_practice_permission(SERVICES_MANAGE.key)
    @extend_schema(
        operation_id="practice_services_archive",
        summary="Archive a service (it can't be bought; it stays on engagements)",
        request=None,
        responses=PracticeServiceSerializer,
    )
    def post(self, request: Request, service_id: uuid.UUID) -> Response:
        service = catalogue.archive_service(_service(request, service_id, SERVICES_MANAGE))
        return Response(present_service(service))

    @requires_permission(AUTHENTICATED)  # practice.services.manage (checked here)
    @checks_practice_permission(SERVICES_MANAGE.key)
    @extend_schema(
        operation_id="practice_services_unarchive",
        summary="Undo the archive",
        responses=PracticeServiceSerializer,
    )
    def delete(self, request: Request, service_id: uuid.UUID) -> Response:
        service = catalogue.unarchive_service(_service(request, service_id, SERVICES_MANAGE))
        return Response(present_service(service))


class ServicePriceListView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.services.view (checked here)
    @checks_practice_permission(SERVICES_VIEW.key)
    @extend_schema(
        operation_id="practice_services_prices",
        summary="The service's price schedule",
        responses=PracticePriceListSerializer,
    )
    def get(self, request: Request, service_id: uuid.UUID) -> Response:
        service = _service(request, service_id, SERVICES_VIEW)
        rows = (
            ServicePrice.objects.for_practice(service.practice_id)
            .filter(service=service, deleted_at__isnull=True)
            .order_by("effective_from")
        )
        return Response({"prices": [present_price(p) for p in rows]})

    @requires_permission(AUTHENTICATED)  # practice.services.manage (checked here)
    @checks_practice_permission(SERVICES_MANAGE.key)
    @extend_schema(
        operation_id="practice_services_prices_schedule",
        summary="Schedule a price from today or a later date",
        request=PracticePriceWriteSerializer,
        responses={201: PracticeServicePriceSerializer},
    )
    def post(self, request: Request, service_id: uuid.UUID) -> Response:
        service = _service(request, service_id, SERVICES_MANAGE)
        payload = PracticePriceWriteSerializer(data=data(request))
        payload.is_valid(raise_exception=True)
        with refused("amount"):
            price = catalogue.schedule_price(
                service,
                payload.validated_data["amount"],
                payload.validated_data.get("effective_from"),
                user=request.user,
            )
        return Response(present_price(price), status=status.HTTP_201_CREATED)


class ServicePriceDetailView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.services.manage (checked here)
    @checks_practice_permission(SERVICES_MANAGE.key)
    @extend_schema(
        operation_id="practice_services_prices_remove",
        summary="Withdraw a price that hasn't started yet",
        responses={204: None},
    )
    def delete(self, request: Request, service_id: uuid.UUID, price_id: uuid.UUID) -> Response:
        service = _service(request, service_id, SERVICES_MANAGE)
        price = (
            ServicePrice.objects.for_practice(service.practice_id)
            .filter(service=service, public_id=price_id, deleted_at__isnull=True)
            .first()
        )
        if price is None:
            raise NotFound
        with refused("effective_from"):
            catalogue.remove_price(price)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CategoryListView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.services.view (checked here)
    @checks_practice_permission(SERVICES_VIEW.key)
    @extend_schema(
        operation_id="practice_service_categories_list",
        summary="The practice's service categories",
        parameters=[PRACTICE_PARAM],
        responses=PracticeCategoryListSerializer,
    )
    def get(self, request: Request) -> Response:
        from django.db.models import Count

        practice = practice_for(request, SERVICES_VIEW)
        rows = (
            ServiceCategory.objects.for_practice(practice)
            .filter(deleted_at__isnull=True)
            .annotate(
                service_count=Count(
                    "services",
                    filter=Q(services__deleted_at__isnull=True, services__archived_at__isnull=True),
                )
            )
        )
        return Response(
            {
                "categories": [
                    {"id": c.public_id, "name": c.name, "service_count": c.service_count}
                    for c in rows
                ]
            }
        )

    @requires_permission(AUTHENTICATED)  # practice.services.manage (checked here)
    @checks_practice_permission(SERVICES_MANAGE.key)
    @extend_schema(
        operation_id="practice_service_categories_create",
        summary="Add a service category",
        request=PracticeCategoryWriteSerializer,
        responses={201: PracticeCategorySerializer},
    )
    def post(self, request: Request) -> Response:
        from django.db import IntegrityError, transaction
        from django.utils.translation import gettext as _

        practice = practice_for(request, SERVICES_MANAGE)  # 404 / 403 before any 400
        payload = PracticeCategoryWriteSerializer(data=data(request))
        payload.is_valid(raise_exception=True)
        name = " ".join(payload.validated_data["name"].split())
        if not name:
            raise Refused(_("Give the category a name."), "practice.category.name", "name")
        try:
            with transaction.atomic(), practice_context(practice):
                row = ServiceCategory.objects.create(name=name, created_by=request.user)
        except IntegrityError:
            raise Refused(
                _("There's already a category called %(name)s.") % {"name": name},
                "practice.category.name_taken",
                "name",
            ) from None
        return Response(
            {"id": row.public_id, "name": row.name, "service_count": 0},
            status=status.HTTP_201_CREATED,
        )


class TaxCodesView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.services.view (checked here)
    @checks_practice_permission(SERVICES_VIEW.key)
    @extend_schema(
        operation_id="practice_services_tax_codes",
        summary="Sales tax codes a service can use today",
        parameters=[PRACTICE_PARAM],
        responses=PracticeTaxCodesSerializer,
    )
    def get(self, request: Request) -> Response:
        from numo9.tax.resolver import codes_available

        practice = practice_for(request, SERVICES_VIEW)
        day = catalogue.today()
        organisation = billing_organisation(practice)
        registered = catalogue.is_registered(practice, day)
        if registered and organisation is not None:
            codes = [
                {
                    "id": str(c.public_id),
                    "code": c.code,
                    "name": c.name or c.code,
                    "side": c.side,
                    "type": c.type,
                    "effective_from": c.effective_from,
                    "effective_to": c.effective_to,
                }
                for c in codes_available("sales", day, organisation)
            ]
        else:  # not registered: the only code a service can carry (O-01-T05)
            codes = [
                {
                    "id": catalogue.OUT_OF_SCOPE,
                    "code": catalogue.OUT_OF_SCOPE,
                    "name": str(_out_of_scope()),
                    "side": "sales",
                    "type": "out_of_scope",
                    "effective_from": dt.date(2000, 1, 1),
                    "effective_to": None,
                }
            ]
        return Response(
            {
                "registered": registered,
                "billing_organisation": (
                    {"id": organisation.public_id, "name": organisation.name}
                    if organisation
                    else None
                ),
                "codes": codes,
            }
        )


class PracticeServiceHistorySerializer(serializers.Serializer[Any]):
    events = serializers.ListField(child=serializers.DictField())


def service_history(service: Service) -> list[dict[str, Any]]:
    """The audit trail of a service and of every price it had (O-01-T08), newest first: who
    changed what, with the old and new value of each field — as the A-04 viewer shows events."""
    from numo9.audit.models import AuditEvent
    from numo9.audit.presenter import event_data

    price_ids = [
        str(public_id)
        for public_id in ServicePrice._base_manager.filter(service=service).values_list(
            "public_id", flat=True
        )
    ]
    events = (
        AuditEvent.platform_events.filter(practice_id=service.practice_id)
        .filter(
            Q(object_type="practice.Service", object_id=str(service.public_id))
            | Q(object_type="practice.ServicePrice", object_id__in=price_ids)
        )
        .select_related("actor_user", "impersonator")
        .order_by("-created_at", "-id")[:500]
    )
    return [event_data(event, full=True) for event in events]


class ServiceHistoryView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.services.view (checked here)
    @checks_practice_permission(SERVICES_VIEW.key)
    @extend_schema(
        operation_id="practice_services_history",
        summary="Audit trail of a service and its prices (field old / new values)",
        responses=PracticeServiceHistorySerializer,
    )
    def get(self, request: Request, service_id: uuid.UUID) -> Response:
        return Response({"events": service_history(_service(request, service_id, SERVICES_VIEW))})


class StarterSetView(APIView):
    required_feature = FEATURES

    @requires_permission(AUTHENTICATED)  # practice.services.manage (checked here)
    @checks_practice_permission(SERVICES_MANAGE.key)
    @extend_schema(
        operation_id="practice_services_starter",
        summary="Add the starter set of five Canadian services (idempotent)",
        request=None,
        responses={200: PracticeServiceListSerializer},
    )
    def post(self, request: Request) -> Response:
        from django.utils import translation

        from .starter import add_starter_set

        practice = practice_for(request, SERVICES_MANAGE)
        created = add_starter_set(practice, user=request.user, language=translation.get_language())
        day = catalogue.today()
        return Response(
            {
                "practice": practice.public_id,
                "count": len(created),
                "archived_count": 0,
                "services": [present_service(s, day) for s in created],
            }
        )
