"""Earnings, deductions and benefits API (N-03-T12), under ``/api/v1/o/<org>/payroll/``.

- ``item-types`` — ``GET`` the organisation's pay item types (system types are seeded on first
  use; ``category``, ``active``, ``q`` filter), each with its treatment flags, calculation, GL
  account, T4 / T4A / RL-1 reporting (``reporting``: where the amounts land) and the fields a
  system type keeps (``locked``); ``POST`` a type of the organisation's own (the N-03-T05 rules:
  400 with the field and the cause);
- ``item-types/<id>`` — ``GET``; ``PATCH`` (a system type keeps its treatment, calculation and
  boxes: ``payroll.item_type.system_locked``); ``DELETE`` archives a custom type — 409
  ``payroll.item_type.system`` for a system type (deactivate it instead) and
  ``payroll.item_type.in_use`` while pay items of it are in force;
- ``box-codes?q=&slip=`` — the box / code picker (T4, T4A, RL-1 reference data, the request's
  language; search by number or words);
- ``employer-rates`` — ``GET`` / ``POST``; ``employer-rates/<id>`` — ``GET`` / ``PATCH`` /
  ``DELETE`` (archive): EHT, WCB and RRSP match rates and thresholds (N-03-T11);
- ``workers/<worker>/pay-items`` — ``GET`` the employee's pay items with their status on
  ``date`` (today by default: current, scheduled, ended) / ``POST``;
  ``workers/<worker>/pay-items/<id>`` — ``GET`` / ``PATCH`` / ``DELETE`` (archive);
- ``automobile-benefit`` — ``POST`` the calculator's inputs (+ ``pay_date``): every step, the
  total and the amount per pay, from the edition in force (400 ``payroll.automobile.*``).

Feature keys ``payroll.core.read`` (``GET``, the calculator) / ``payroll.core.write``;
permissions ``payroll.items.view``, ``payroll.items.manage`` (types and rates),
``payroll.pay_items.manage`` (employees' pay items). Another organisation's record is a 404.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .box_codes import reporting_of, search
from .item_models import LOCKED_ON_SYSTEM, TREATMENT_FLAGS
from .item_seed import display_name, ensure_system_item_types
from .models import (
    CalcMethod,
    EmployerContributionRate,
    Formula,
    PayItemCategory,
    PayItemFrequency,
    PayItemType,
    PercentBase,
    SlipType,
    WorkerPayItem,
)
from .permissions import ITEMS_MANAGE, ITEMS_VIEW, PAY_ITEMS_MANAGE

READ = "payroll.core.read"
WRITE = "payroll.core.write"


def _s(value: Any) -> str | None:
    return None if value is None else f"{value}"


def _one(model: Any, public_id: Any, **filters: Any) -> Any:
    try:
        found = model.objects.filter(
            public_id=public_id, deleted_at__isnull=True, **filters
        ).first()
    except DjangoValidationError:
        found = None
    if found is None:
        raise NotFound
    return found


def _ref(model: Any, public_id: Any, field: str) -> Any:
    if public_id in (None, ""):
        return None
    try:
        found = model.objects.filter(public_id=public_id, deleted_at__isnull=True).first()
    except DjangoValidationError:
        found = None
    if found is None:
        raise drf_errors(
            DjangoValidationError(
                {field: DjangoValidationError(_("There's no such record."), code="invalid")}
            )
        )
    return found


def _save(row: Any) -> None:
    try:
        with transaction.atomic():
            row.full_clean()
            row.save()
    except DjangoValidationError as error:
        raise drf_errors(error) from error


def _conflict(code: str, detail: str) -> Response:
    return Response({"code": code, "detail": detail}, status=status.HTTP_409_CONFLICT)


def _valid(serializer: type[serializers.Serializer[Any]], data: Any) -> dict[str, Any]:
    incoming = serializer(data=data, partial=True)
    incoming.is_valid(raise_exception=True)
    return dict(incoming.validated_data)


def _language() -> str:
    return get_language() or "en"


# ---- output ------------------------------------------------------------------------------------


def _account(account: Any) -> dict[str, Any] | None:
    if account is None:
        return None
    return {
        "id": str(account.public_id),
        "code": account.code,
        "name": account.name_in(_language()),
    }


def item_type_body(row: PayItemType) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        "code": row.code,
        "name": row.name,
        "display_name": display_name(row),
        "description": row.description,
        "category": row.category,
        "category_label": str(PayItemCategory(row.category).label),
        "kind": row.kind,
        "flags": {flag: getattr(row, flag) for flag in TREATMENT_FLAGS},
        "calc_method": row.calc_method,
        "multiplier": _s(row.multiplier),
        "percent_base": row.percent_base,
        "base_type": str(row.base_type.public_id) if row.base_type_id and row.base_type else None,
        "formula": row.formula,
        "gl_account": _account(row.gl_account if row.gl_account_id else None),
        "t4_box": row.t4_box,
        "t4_code": row.t4_code,
        "t4a_box": row.t4a_box,
        "rl1_box": row.rl1_box,
        "not_reported": row.not_reported,
        "reporting": [{"slip": slip, "code": code} for slip, code in reporting_of(row)],
        "is_system": row.is_system,
        "locked": list(LOCKED_ON_SYSTEM) if row.is_system else [],
        "active": row.active,
        "sort": row.sort,
    }


def box_code_body(row: Any, language: str) -> dict[str, Any]:
    return {
        "slip": row.slip,
        "kind": row.kind,
        "code": row.code,
        "title": row.title_in(language),
        "description": row.description_in(language),
        "included_in": row.included_in,
    }


def rate_body(row: EmployerContributionRate) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        "item_type": str(row.item_type.public_id),
        "item_type_code": row.item_type.code,
        "jurisdiction": row.jurisdiction,
        "rate": _s(row.rate),
        "annual_exemption": _s(row.annual_exemption),
        "max_assessable": _s(row.max_assessable),
        "annual_cap": _s(row.annual_cap),
        "cap_percent_of_gross": _s(row.cap_percent_of_gross),
        "effective_from": row.effective_from,
        "effective_to": row.effective_to,
        "source": row.source,
        "confirmed": row.confirmed,
    }


def pay_item_body(row: WorkerPayItem, day: dt.date) -> dict[str, Any]:
    kind = row.item_type
    return {
        "id": str(row.public_id),
        "worker": str(row.worker.public_id),
        "item_type": {
            "id": str(kind.public_id),
            "code": kind.code,
            "name": display_name(kind),
            "category": kind.category,
            "calc_method": kind.calc_method,
            "formula": kind.formula,
            "flags": {flag: getattr(kind, flag) for flag in TREATMENT_FLAGS},
        },
        "amount": _s(row.amount),
        "quantity": _s(row.quantity),
        "rate": _s(row.rate),
        "frequency": row.frequency,
        "effective_from": row.effective_from,
        "effective_to": row.effective_to,
        "inputs": row.inputs,
        "note": row.note,
        "status": row.status_on(day),
    }


# ---- input -------------------------------------------------------------------------------------


def _choice(choices: Any) -> serializers.ChoiceField:
    return serializers.ChoiceField(choices=choices.choices, required=False)


class ItemTypeInput(serializers.Serializer[Any]):
    code = serializers.CharField(max_length=40, required=False)
    name = serializers.CharField(max_length=100, required=False)
    description = serializers.CharField(max_length=300, allow_blank=True, required=False)
    category = _choice(PayItemCategory)
    calc_method = _choice(CalcMethod)
    multiplier = serializers.DecimalField(max_digits=6, decimal_places=4, required=False)
    percent_base = serializers.ChoiceField(
        choices=[("", ""), *PercentBase.choices], allow_blank=True, required=False
    )
    base_type = serializers.UUIDField(allow_null=True, required=False)
    formula = serializers.ChoiceField(
        choices=[("", ""), *Formula.choices], allow_blank=True, required=False
    )
    gl_account = serializers.UUIDField(allow_null=True, required=False)
    t4_box = serializers.CharField(max_length=4, allow_blank=True, required=False)
    t4_code = serializers.CharField(max_length=4, allow_blank=True, required=False)
    t4a_box = serializers.CharField(max_length=4, allow_blank=True, required=False)
    rl1_box = serializers.CharField(max_length=4, allow_blank=True, required=False)
    not_reported = serializers.BooleanField(required=False)
    active = serializers.BooleanField(required=False)
    sort = serializers.IntegerField(min_value=0, max_value=32767, required=False)
    flags = serializers.DictField(child=serializers.BooleanField(), required=False)


def _apply_type(row: PayItemType, data: dict[str, Any]) -> None:
    from numo9.ledger.models import Account

    plain = (
        "code",
        "name",
        "description",
        "category",
        "calc_method",
        "multiplier",
        "percent_base",
        "formula",
        "t4_box",
        "t4_code",
        "t4a_box",
        "rl1_box",
        "not_reported",
        "active",
        "sort",
    )
    for field in plain:
        if field in data:
            setattr(row, field, data[field])
    for flag, value in (data.get("flags") or {}).items():
        if flag in TREATMENT_FLAGS:
            setattr(row, flag, value)
    if "base_type" in data:
        row.base_type = _ref(PayItemType, data["base_type"], "base_type")
    if "gl_account" in data:
        row.gl_account = _ref(Account, data["gl_account"], "gl_account")


class RateInput(serializers.Serializer[Any]):
    item_type = serializers.UUIDField(required=False)
    jurisdiction = serializers.CharField(max_length=2, allow_blank=True, required=False)
    rate = serializers.DecimalField(max_digits=10, decimal_places=6, required=False)
    annual_exemption = serializers.DecimalField(
        max_digits=18, decimal_places=2, allow_null=True, required=False
    )
    max_assessable = serializers.DecimalField(
        max_digits=18, decimal_places=2, allow_null=True, required=False
    )
    annual_cap = serializers.DecimalField(
        max_digits=18, decimal_places=2, allow_null=True, required=False
    )
    cap_percent_of_gross = serializers.DecimalField(
        max_digits=10, decimal_places=6, allow_null=True, required=False
    )
    effective_from = serializers.DateField(required=False)
    effective_to = serializers.DateField(allow_null=True, required=False)
    confirmed = serializers.BooleanField(required=False)


def _rate_data(raw: Any) -> dict[str, Any]:
    """``source`` is read here: a serializer field can't be called ``source``."""
    data = _valid(RateInput, raw)
    if isinstance(raw, dict) and "source" in raw:
        data["source"] = str(raw["source"] or "")[:300]
    return data


def _apply_rate(row: EmployerContributionRate, data: dict[str, Any]) -> None:
    for field, value in data.items():
        if field == "item_type":
            row.item_type = _ref(PayItemType, value, "item_type")
        else:
            setattr(row, field, value)


class PayItemInput(serializers.Serializer[Any]):
    item_type = serializers.UUIDField(required=False)
    amount = serializers.DecimalField(
        max_digits=18, decimal_places=2, allow_null=True, required=False
    )
    quantity = serializers.DecimalField(
        max_digits=10, decimal_places=2, allow_null=True, required=False
    )
    rate = serializers.DecimalField(
        max_digits=14, decimal_places=4, allow_null=True, required=False
    )
    frequency = _choice(PayItemFrequency)
    effective_from = serializers.DateField(required=False)
    effective_to = serializers.DateField(allow_null=True, required=False)
    inputs = serializers.DictField(required=False)
    note = serializers.CharField(max_length=300, allow_blank=True, required=False)


def _apply_pay_item(row: WorkerPayItem, data: dict[str, Any]) -> None:
    for field, value in data.items():
        if field == "item_type":
            row.item_type = _ref(PayItemType, value, "item_type")
        else:
            setattr(row, field, value)


# ---- item types --------------------------------------------------------------------------------


class ItemTypeListView(APIView):
    queryset = PayItemType._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_item_types_list",
        parameters=[
            OpenApiParameter("category", OpenApiTypes.STR),
            OpenApiParameter("active", OpenApiTypes.BOOL),
            OpenApiParameter("q", OpenApiTypes.STR),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        ensure_system_item_types(current_org())
        rows = PayItemType.objects.filter(deleted_at__isnull=True).select_related(
            "gl_account", "base_type"
        )
        category = request.query_params.get("category")
        if category:
            rows = rows.filter(category=category)
        active = request.query_params.get("active")
        if active in ("true", "1"):
            rows = rows.filter(active=True)
        elif active in ("false", "0"):
            rows = rows.filter(active=False)
        text = (request.query_params.get("q") or "").strip()
        if text:
            rows = rows.filter(
                models.Q(name__icontains=text)
                | models.Q(code__icontains=text)
                | models.Q(t4_code__iexact=text)
                | models.Q(t4_box__iexact=text)
            )
        return Response({"results": [item_type_body(r) for r in rows]})

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_item_types_create",
        request=ItemTypeInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _valid(ItemTypeInput, request.data)
        row = PayItemType(organisation=current_org())
        _apply_type(row, data)
        _save(row)
        return Response(item_type_body(row), status=status.HTTP_201_CREATED)


class ItemTypeDetailView(APIView):
    queryset = PayItemType._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="payroll_item_type_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(item_type_body(_one(PayItemType, public_id)))

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_item_type_update",
        request=ItemTypeInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _one(PayItemType, public_id)
        _apply_type(row, _valid(ItemTypeInput, request.data))
        _save(row)
        return Response(item_type_body(row))

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="payroll_item_type_archive", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _one(PayItemType, public_id)
        if row.is_system:
            return _conflict(
                "payroll.item_type.system",
                _("%(name)s is a system type: make it inactive instead of archiving it.")
                % {"name": row.name},
            )
        today = timezone.localdate()
        in_force = WorkerPayItem.objects.filter(item_type=row, deleted_at__isnull=True).filter(
            models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=today)
        )
        if in_force.exists():
            return _conflict(
                "payroll.item_type.in_use",
                _("Employees have %(name)s in force: end their pay items first.")
                % {"name": row.name},
            )
        row.soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class BoxCodeListView(APIView):
    queryset = PayItemType._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_box_codes_list",
        parameters=[
            OpenApiParameter("q", OpenApiTypes.STR),
            OpenApiParameter("slip", OpenApiTypes.STR, description="T4, T4A or RL1"),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        slip = (request.query_params.get("slip") or "").upper() or None
        if slip is not None and slip not in SlipType.values:
            return Response(
                {"slip": [_("Choose T4, T4A or RL1.")], "code": "payroll.box_code.slip"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        language = _language()
        rows = search(request.query_params.get("q") or "", slip=slip, language=language)
        return Response({"results": [box_code_body(r, language) for r in rows]})


# ---- employer rates ----------------------------------------------------------------------------


class RateListView(APIView):
    queryset = EmployerContributionRate._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="payroll_employer_rates_list", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        ensure_system_item_types(current_org())
        rows = EmployerContributionRate.objects.filter(deleted_at__isnull=True).select_related(
            "item_type"
        )
        return Response({"results": [rate_body(r) for r in rows]})

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_employer_rates_create",
        request=RateInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        row = EmployerContributionRate(organisation=current_org())
        _apply_rate(row, _rate_data(request.data))
        _save(row)
        return Response(rate_body(row), status=status.HTTP_201_CREATED)


class RateDetailView(APIView):
    queryset = EmployerContributionRate._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="payroll_employer_rate_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(rate_body(_one(EmployerContributionRate, public_id)))

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_employer_rate_update",
        request=RateInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _one(EmployerContributionRate, public_id)
        _apply_rate(row, _rate_data(request.data))
        _save(row)
        return Response(rate_body(row))

    @requires_permission(ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="payroll_employer_rate_archive", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        _one(EmployerContributionRate, public_id).soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---- employees' pay items ----------------------------------------------------------------------


def _worker(public_id: Any) -> Any:
    from numo9.people.models import Worker

    return _one(Worker, public_id)


def _day(request: Request) -> dt.date:
    raw = request.query_params.get("date") or ""
    try:
        return dt.date.fromisoformat(raw) if raw else timezone.localdate()
    except ValueError:
        return timezone.localdate()


class PayItemListView(APIView):
    queryset = WorkerPayItem._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_pay_items_list",
        parameters=[OpenApiParameter("date", OpenApiTypes.DATE)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, worker_public_id: Any) -> Response:
        person = _worker(worker_public_id)
        day = _day(request)
        rows = WorkerPayItem.objects.filter(worker=person, deleted_at__isnull=True).select_related(
            "item_type", "worker"
        )
        return Response({"results": [pay_item_body(r, day) for r in rows]})

    @requires_permission(PAY_ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_pay_items_create",
        request=PayItemInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, worker_public_id: Any) -> Response:
        person = _worker(worker_public_id)
        ensure_system_item_types(current_org())
        data = _valid(PayItemInput, request.data)
        if "item_type" not in data or "effective_from" not in data:
            missing = "item_type" if "item_type" not in data else "effective_from"
            return Response(
                {missing: [_("This field is required.")]}, status=status.HTTP_400_BAD_REQUEST
            )
        row = WorkerPayItem(organisation=current_org(), worker=person)
        _apply_pay_item(row, data)
        _save(row)
        return Response(pay_item_body(row, timezone.localdate()), status=status.HTTP_201_CREATED)


class PayItemDetailView(APIView):
    queryset = WorkerPayItem._base_manager.none()

    def _row(self, worker_public_id: Any, public_id: Any) -> WorkerPayItem:
        person = _worker(worker_public_id)
        row: WorkerPayItem = _one(WorkerPayItem, public_id, worker=person)
        return row

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="payroll_pay_item_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, worker_public_id: Any, public_id: Any) -> Response:
        return Response(pay_item_body(self._row(worker_public_id, public_id), _day(request)))

    @requires_permission(PAY_ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_pay_item_update",
        request=PayItemInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, worker_public_id: Any, public_id: Any) -> Response:
        row = self._row(worker_public_id, public_id)
        data = _valid(PayItemInput, request.data)
        data.pop("item_type", None)  # a different type is a new pay item
        _apply_pay_item(row, data)
        _save(row)
        return Response(pay_item_body(row, timezone.localdate()))

    @requires_permission(PAY_ITEMS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="payroll_pay_item_archive", responses={204: None})
    def delete(self, request: Request, org: Any, worker_public_id: Any, public_id: Any) -> Response:
        self._row(worker_public_id, public_id).soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---- automobile calculator ---------------------------------------------------------------------


class AutomobileBenefitView(APIView):
    queryset = PayItemType._base_manager.none()

    @requires_permission(ITEMS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_automobile_benefit",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from .automobile import AutomobileError, AutomobileInputs, calculate, rates_for
        from .models import PayrollError

        data = dict(request.data) if isinstance(request.data, dict) else {}
        raw_date = str(data.pop("pay_date", "") or "")
        try:
            pay_date = dt.date.fromisoformat(raw_date) if raw_date else timezone.localdate()
        except ValueError:
            return Response(
                {"pay_date": [_("Write the date as YYYY-MM-DD.")], "code": "payroll.date"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            result = calculate(AutomobileInputs.from_dict(data), rates_for(pay_date))
        except (AutomobileError, PayrollError) as error:
            if hasattr(error, "error_dict"):
                raise drf_errors(error) from error
            message = str(error.message % (error.params or {}))
            return Response(
                {"code": error.code, "detail": message}, status=status.HTTP_400_BAD_REQUEST
            )
        return Response({"pay_date": pay_date.isoformat(), **result.as_dict()})
