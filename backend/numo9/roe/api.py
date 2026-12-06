"""Record of Employment endpoints (N-09-T08), under ``/api/v1/o/<org>/payroll/roe/``.

- ``GET roe/`` — the ROEs, newest final pay period first (``?status=``, ``?worker=<id>``), with
  status, due date, serial number and validation counts; ``POST roe/`` ``{"worker", "reason",
  …blocks}`` — a draft from the prefill overlaid with what was entered (201 with the detail);
- ``GET roe/prefill?worker=<id>`` — the suggested blocks of a new ROE and where each came from
  (people / HR, pay schedule, organisation; payroll history through
  ``prefill.PREFILL_PROVIDERS`` — N-09-T03 seam);
- ``GET roe/reference`` — reason codes, pay-period rules, block 17A / 17C / 19 codes, recall
  codes, languages, statuses, the form's sections;
- ``GET / PATCH / DELETE roe/<id>`` — the detail (blocks, employer and employee blocks read from
  the records with the SIN masked, 15C, 17 / 19 lines, validation per block, what the person may
  do); PATCH changes blocks of a draft; DELETE removes a draft (soft delete);
- ``PUT roe/<id>/pay-periods`` ``{"pay_periods": [{"period_number", "amount"}]}`` — replaces
  block 15C and sets 15B to the sum of the type's 15B pay periods (data);
- ``PUT roe/<id>/payments`` ``{"payments": [{"block", "code", "start_date", "end_date",
  "amount", "period"}]}`` — replaces blocks 17A / 17B / 17C / 19;
- ``POST roe/<id>/ready`` (400 ``roe.incomplete`` with the validation), ``/draft``,
  ``/submit`` ``{"serial_number", "submitted_at"?}``, ``/amend`` (201 with the new draft);
- ``GET roe/<id>/summary.pdf`` — the printable summary (``?locale=``);
- ``GET roe/<id>/export.xml`` and ``GET roe/export.xml?ids=<id>,<id>`` — the ROE Web XML (one
  ROE or a bulk file); 400 ``roe.incomplete`` with each ROE's validation when one isn't complete.

Refusals are 400 with the ``roe.…`` codes (DRF field errors). Another organisation's ROE or worker
is a 404. Permissions ``payroll.roe.view`` / ``.manage`` / ``.generate``.

Feature keys: ``payroll.core.read`` / ``payroll.core.write`` — the ``payroll.yearend`` key isn't
in the catalogue on this branch (another deliverable adds it); switching is the one-line change
of ``READ`` / ``WRITE`` below.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.http import HttpResponse
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.orgsettings.api import drf_errors
from numo9.orgsettings.locks import acting_user
from numo9.rbac.drf import requires_permission
from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import current_org

from . import workflow
from .export import build_xml, file_name
from .identity import employee, employer
from .models import (
    ROE,
    Language,
    PaymentBlock,
    PaymentPeriod,
    PayPeriodType,
    RecallCode,
    RoeError,
    ROEMoneyCode,
    ROEPayment,
    ROEPayPeriodEarning,
    ROEPayPeriodRule,
    ROEReasonCode,
    ROEStatus,
)
from .pdf import summary_pdf
from .permissions import ROE_EXPORT, ROE_MANAGE, ROE_VIEW
from .prefill import create_roe, prefill
from .validation import SECTIONS, validate

#: Seam: the ``payroll.yearend`` keys once they are in the catalogue (N-08-T20).
READ = "payroll.core.read"
WRITE = "payroll.core.write"
EDITABLE = frozenset({ROEStatus.DRAFT})
#: Blocks a new ROE can't be created without (entered, or prefilled).
REQUIRED_DATES = ("pay_period_type", "first_day_worked", "last_day_paid", "final_pay_period_end")


def _money(value: Any) -> str | None:
    return None if value is None else f"{Decimal(value):.2f}"


def _day(value: Any) -> str | None:
    return value.isoformat() if value else None


def _choices(choices: Any) -> list[dict[str, str]]:
    return [{"value": value, "label": str(label)} for value, label in choices]


def _can(user: Any, roe: ROE | None = None) -> dict[str, bool]:
    organisation = current_org()
    manage = bool(user and organisation and has_perm(user, organisation, ROE_MANAGE.key))
    export = bool(user and organisation and has_perm(user, organisation, ROE_EXPORT.key))
    if roe is None:
        return {"manage": manage, "export": export}
    return {
        "edit": manage and roe.status in EDITABLE,
        "ready": manage and roe.status == ROEStatus.DRAFT,
        "draft": manage and roe.status == ROEStatus.READY,
        "submit": manage and roe.status == ROEStatus.READY,
        "amend": manage
        and roe.status == ROEStatus.SUBMITTED
        and workflow.open_amendment(roe) is None,
        "delete": manage and roe.status == ROEStatus.DRAFT,
        "export": export,
    }


def worker_ref(worker: Any) -> dict[str, Any]:
    return {
        "id": str(worker.public_id),
        "name": f"{worker.legal_first_name} {worker.legal_last_name}".strip(),
        "employee_number": worker.employee_number,
        "termination_date": _day(worker.termination_date),
    }


def row(roe: ROE) -> dict[str, Any]:
    report = validate(roe)
    return {
        "id": str(roe.public_id),
        "worker": worker_ref(roe.worker),
        "status": roe.status,
        "status_label": str(ROEStatus(roe.status).label),
        "serial_number": roe.serial_number,
        "amends": roe.amends.serial_number if roe.amends_id and roe.amends else None,
        "reason": roe.reason.code,
        "last_day_paid": _day(roe.last_day_paid),
        "final_pay_period_end": _day(roe.final_pay_period_end),
        "due_on": _day(roe.due_on),
        "errors": len(report.errors),
        "warnings": len(report.warnings),
    }


def detail(roe: ROE, user: Any) -> dict[str, Any]:
    work, who = employer(roe), employee(roe)
    rule = ROEPayPeriodRule.objects.filter(code=roe.pay_period_type).first()
    amendment = workflow.open_amendment(roe)
    periods = roe.pay_periods.all().order_by("period_number")
    payments = roe.payments.all().order_by("block", "start_date", "id")
    return {
        **row(roe),
        "amends": (
            {"id": str(roe.amends.public_id), "serial_number": roe.amends.serial_number}
            if roe.amends_id and roe.amends
            else None
        ),
        "amendment": {"id": str(amendment.public_id)} if amendment else None,
        "fields": {
            "payroll_reference": roe.payroll_reference,
            "pay_period_type": roe.pay_period_type,
            "first_day_worked": _day(roe.first_day_worked),
            "last_day_paid": _day(roe.last_day_paid),
            "final_pay_period_end": _day(roe.final_pay_period_end),
            "occupation": roe.occupation,
            "recall_code": roe.recall_code,
            "recall_date": _day(roe.recall_date),
            "insurable_hours": _money(roe.insurable_hours),
            "insurable_earnings": _money(roe.insurable_earnings),
            "reason": roe.reason.code,
            "contact_name": roe.contact_name,
            "contact_phone": roe.contact_phone,
            "comments": roe.comments,
            "language": roe.language,
        },
        "rule": (
            {
                "hours_periods": rule.hours_periods,
                "earnings_periods": rule.earnings_periods,
                "total_earnings_periods": rule.total_earnings_periods,
            }
            if rule
            else None
        ),
        "pay_periods": [
            {"period_number": p.period_number, "amount": _money(p.amount)} for p in periods
        ],
        "payments": [
            {
                "id": str(p.public_id),
                "block": p.block,
                "code": p.code,
                "start_date": _day(p.start_date),
                "end_date": _day(p.end_date),
                "amount": _money(p.amount),
                "period": p.period,
            }
            for p in payments
        ],
        "employer": {
            "name": work.name,
            "address": ", ".join(p for p in (work.line1, work.line2, work.city) if p),
            "province": work.province,
            "postal_code": work.postal_code,
            "rp_number": work.rp_display,
        },
        "employee": {
            "first_name": who.first_name,
            "last_name": who.last_name,
            "address": ", ".join(p for p in (who.line1, who.line2, who.city) if p),
            "province": who.province,
            "postal_code": who.postal_code,
            "sin": who.sin_masked,
        },
        "submitted_at": roe.submitted_at.isoformat() if roe.submitted_at else None,
        "validation": validate(roe).as_dict(),
        "can": _can(user, roe),
    }


def reference() -> dict[str, Any]:
    return {
        "reasons": [
            {
                "code": r.code,
                "group": r.group,
                "name": r.name,
                "recall_allowed": r.recall_allowed,
                "needs_comment": r.needs_comment,
            }
            for r in ROEReasonCode.objects.filter(active=True)
        ],
        "pay_period_types": [
            {
                "code": r.code,
                "name": r.name,
                "periods_per_year": r.periods_per_year,
                "hours_periods": r.hours_periods,
                "earnings_periods": r.earnings_periods,
                "total_earnings_periods": r.total_earnings_periods,
            }
            for r in ROEPayPeriodRule.objects.all()
        ],
        "money_codes": [
            {"block": c.block, "code": c.code, "name": c.name}
            for c in ROEMoneyCode.objects.filter(active=True)
        ],
        "blocks": _choices(PaymentBlock.choices),
        "recall_codes": _choices(RecallCode.choices),
        "languages": _choices(Language.choices),
        "periods": _choices(PaymentPeriod.choices),
        "statuses": _choices(ROEStatus.choices),
        "sections": [{"key": key, "blocks": list(blocks)} for key, blocks in SECTIONS],
    }


def _roe(public_id: Any) -> ROE:
    found: ROE | None = (
        ROE.objects.filter(public_id=public_id, deleted_at__isnull=True)
        .select_related("worker", "reason", "amends", "organisation")
        .first()
    )
    if found is None:
        raise NotFound(_("There's no Record of Employment with this id in this organisation."))
    return found


def _worker(public_id: Any) -> Any:
    from numo9.people.models import Worker

    found = Worker.objects.filter(public_id=public_id, deleted_at__isnull=True).first()
    if found is None:
        raise NotFound(_("There's no worker with this id in this organisation."))
    return found


def _incomplete(roes: list[ROE]) -> Response:
    return Response(
        {
            "code": "roe.incomplete",
            "detail": _("Fix the problems listed before continuing."),
            "validation": {str(r.public_id): validate(r).as_dict() for r in roes},
        },
        status=status.HTTP_400_BAD_REQUEST,
    )


def _editable(roe: ROE) -> None:
    if roe.status not in EDITABLE:
        raise serializers.ValidationError(
            {
                "status": [
                    _(
                        "Only a draft ROE can be changed. Move it back to draft, or amend a "
                        "submitted ROE."
                    )
                ]
            },
            code="roe.not_draft",
        )


class BlocksSerializer(serializers.Serializer[Any]):
    payroll_reference = serializers.CharField(allow_blank=True, max_length=15, required=False)
    pay_period_type = serializers.ChoiceField(choices=PayPeriodType.choices, required=False)
    first_day_worked = serializers.DateField(required=False)
    last_day_paid = serializers.DateField(required=False)
    final_pay_period_end = serializers.DateField(required=False)
    occupation = serializers.CharField(allow_blank=True, max_length=40, required=False)
    recall_code = serializers.ChoiceField(choices=RecallCode.choices, required=False)
    recall_date = serializers.DateField(allow_null=True, required=False)
    insurable_hours = serializers.DecimalField(
        max_digits=7, decimal_places=2, min_value=Decimal("0"), allow_null=True, required=False
    )
    insurable_earnings = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0"), allow_null=True, required=False
    )
    reason = serializers.SlugRelatedField(
        slug_field="code", queryset=ROEReasonCode.objects.filter(active=True), required=False
    )
    contact_name = serializers.CharField(allow_blank=True, max_length=60, required=False)
    contact_phone = serializers.CharField(allow_blank=True, max_length=20, required=False)
    comments = serializers.CharField(allow_blank=True, max_length=500, required=False)
    language = serializers.ChoiceField(choices=Language.choices, required=False)


class CreateSerializer(BlocksSerializer):
    worker = serializers.UUIDField()
    reason = serializers.SlugRelatedField(
        slug_field="code", queryset=ROEReasonCode.objects.filter(active=True)
    )


def _save_blocks(roe: ROE, data: dict[str, Any]) -> None:
    if "recall_code" in data and data["recall_code"] != RecallCode.EXPECTED:
        data.setdefault("recall_date", None)
    for name, value in data.items():
        setattr(roe, name, value)
    try:
        roe.full_clean(exclude=["organisation", "worker", "amends", "created_by", "submitted_by"])
        roe.save()
    except DjangoValidationError as error:
        raise drf_errors(error) from None


class ROEListView(APIView):
    queryset = ROE._base_manager.none()

    @requires_permission(ROE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_roe_list",
        summary="Records of Employment with status, due date and validation counts",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = ROE.objects.filter(deleted_at__isnull=True).select_related(
            "worker", "reason", "amends"
        )
        wanted = request.query_params.get("status")
        if wanted:
            if wanted not in ROEStatus.values:
                raise serializers.ValidationError(
                    {"status": [_("Use draft, ready, submitted or amended.")]}
                )
            rows = rows.filter(status=wanted)
        worker = request.query_params.get("worker")
        if worker:
            rows = rows.filter(worker=_worker(worker))
        return Response(
            {
                "roes": [row(r) for r in rows.order_by("-final_pay_period_end", "-id")],
                "can": _can(acting_user()),
            }
        )

    @requires_permission(ROE_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_roe_create",
        summary="Start an ROE for a worker (draft prefilled from HR and payroll data)",
        request=CreateSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        payload = CreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        worker = _worker(data.pop("worker"))
        user = acting_user()
        suggested = prefill(worker, user=user)["values"]
        missing = [
            name
            for name in (
                "pay_period_type",
                "first_day_worked",
                "last_day_paid",
                "final_pay_period_end",
            )
            if name not in data and name not in suggested
        ]
        if missing:
            raise serializers.ValidationError(
                {name: [_("This block can't be prefilled: enter it.")] for name in missing}
            )
        try:
            roe = create_roe(worker, data, user=user)
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response(detail(_roe(roe.public_id), user), status=status.HTTP_201_CREATED)


class ROEPrefillView(APIView):
    queryset = ROE._base_manager.none()

    @requires_permission(ROE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_roe_prefill",
        summary="Suggested blocks of a new ROE for ?worker= and where each came from",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        public_id = request.query_params.get("worker")
        if not public_id:
            raise serializers.ValidationError({"worker": [_("Choose the worker.")]})
        try:
            worker = _worker(public_id)
        except DjangoValidationError:
            raise NotFound(_("There's no worker with this id in this organisation.")) from None
        suggested = prefill(worker, user=acting_user())
        values = {
            k: (v.isoformat() if hasattr(v, "isoformat") else v)
            for k, v in suggested["values"].items()
            if k not in ("pay_periods", "payments")
        }
        return Response(
            {
                "worker": worker_ref(worker),
                "values": values,
                "sources": suggested["sources"],
                "payroll_history": bool(
                    suggested["values"].get("pay_periods") or suggested["values"].get("payments")
                ),
            }
        )


class ROEReferenceView(APIView):
    queryset = ROE._base_manager.none()

    @requires_permission(ROE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_roe_reference",
        summary="ROE reason codes, pay-period rules, block 17 / 19 codes and choices",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(reference())


class ROEDetailView(APIView):
    queryset = ROE._base_manager.none()

    @requires_permission(ROE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_roe_detail",
        summary="An ROE's blocks, validation per block and what the person may do",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(detail(_roe(public_id), acting_user()))

    @requires_permission(ROE_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_roe_update",
        summary="Change blocks of a draft ROE",
        request=BlocksSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        roe = _roe(public_id)
        _editable(roe)
        payload = BlocksSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        _save_blocks(roe, dict(payload.validated_data))
        return Response(detail(_roe(public_id), acting_user()))

    @requires_permission(ROE_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_roe_delete",
        summary="Remove a draft ROE",
        responses={204: None, 400: OpenApiTypes.OBJECT},
    )
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        roe = _roe(public_id)
        _editable(roe)
        roe.soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PeriodSerializer(serializers.Serializer[Any]):
    period_number = serializers.IntegerField(min_value=1, max_value=53)
    amount = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0"))


class PeriodsSerializer(serializers.Serializer[Any]):
    pay_periods = PeriodSerializer(many=True)


class ROEPayPeriodsView(APIView):
    queryset = ROE._base_manager.none()

    @requires_permission(ROE_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_roe_pay_periods",
        summary="Replace block 15C (15B follows: the sum of the type's 15B pay periods)",
        request=PeriodsSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any, public_id: Any) -> Response:
        roe = _roe(public_id)
        _editable(roe)
        payload = PeriodsSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        rows = payload.validated_data["pay_periods"]
        numbers = [r["period_number"] for r in rows]
        if len(numbers) != len(set(numbers)):
            raise serializers.ValidationError(
                {"pay_periods": [_("Each pay period can be entered once.")]}, code="roe.v.gap"
            )
        rule = ROEPayPeriodRule.objects.filter(code=roe.pay_period_type).first()
        with transaction.atomic():
            ROEPayPeriodEarning.objects.filter(roe=roe).delete()
            for item in rows:
                ROEPayPeriodEarning.objects.create(
                    organisation=roe.organisation,
                    roe=roe,
                    period_number=item["period_number"],
                    amount=item["amount"],
                )
            if rule is not None:
                roe.insurable_earnings = sum(
                    (
                        Decimal(r["amount"])
                        for r in rows
                        if r["period_number"] <= rule.total_earnings_periods
                    ),
                    Decimal("0.00"),
                )
                roe.save()
        return Response(detail(_roe(public_id), acting_user()))


class PaymentSerializer(serializers.Serializer[Any]):
    block = serializers.ChoiceField(choices=PaymentBlock.choices)
    code = serializers.CharField(allow_blank=True, max_length=5, default="")
    start_date = serializers.DateField(allow_null=True, required=False, default=None)
    end_date = serializers.DateField(allow_null=True, required=False, default=None)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0"))
    period = serializers.ChoiceField(
        choices=PaymentPeriod.choices, allow_blank=True, required=False, default=""
    )


class PaymentsSerializer(serializers.Serializer[Any]):
    payments = PaymentSerializer(many=True)


class ROEPaymentsView(APIView):
    queryset = ROE._base_manager.none()

    @requires_permission(ROE_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_roe_payments",
        summary="Replace blocks 17A / 17B / 17C / 19",
        request=PaymentsSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any, public_id: Any) -> Response:
        roe = _roe(public_id)
        _editable(roe)
        payload = PaymentsSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                ROEPayment.objects.filter(roe=roe).delete()
                for item in payload.validated_data["payments"]:
                    if item["block"] == PaymentBlock.STAT_HOLIDAY:
                        item["code"] = ""
                    if item["block"] != PaymentBlock.SPECIAL:
                        item["period"] = ""
                    ROEPayment(organisation=roe.organisation, roe=roe, **item).save()
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return Response(detail(_roe(public_id), acting_user()))


class SubmitSerializer(serializers.Serializer[Any]):
    serial_number = serializers.CharField(max_length=20)
    submitted_at = serializers.DateTimeField(required=False, allow_null=True, default=None)


def _act(action: str, request: Request, public_id: Any) -> Response:
    roe = _roe(public_id)
    user = acting_user()
    try:
        if action == "ready":
            if not validate(roe).valid:
                return _incomplete([roe])
            workflow.mark_ready(roe)
        elif action == "draft":
            workflow.back_to_draft(roe)
        elif action == "submit":
            payload = SubmitSerializer(data=request.data)
            payload.is_valid(raise_exception=True)
            data = payload.validated_data
            workflow.submit(
                roe, data["serial_number"], submitted_at=data["submitted_at"], user=user
            )
        else:
            copy = workflow.amend(roe, user=user)
            return Response(detail(_roe(copy.public_id), user), status=status.HTTP_201_CREATED)
    except RoeError as error:
        raise drf_errors(error) from None
    return Response(detail(_roe(public_id), user))


class ROEReadyView(APIView):
    queryset = ROE._base_manager.none()

    @requires_permission(ROE_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_roe_ready",
        summary="Mark a draft ROE ready (every block must pass validation)",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return _act("ready", request, public_id)


class ROEDraftView(APIView):
    queryset = ROE._base_manager.none()

    @requires_permission(ROE_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_roe_back_to_draft",
        summary="Move a ready ROE back to draft",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return _act("draft", request, public_id)


class ROESubmitView(APIView):
    queryset = ROE._base_manager.none()

    @requires_permission(ROE_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_roe_submit",
        summary="Record that the ROE was submitted in ROE Web, with its serial number",
        request=SubmitSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return _act("submit", request, public_id)


class ROEAmendView(APIView):
    queryset = ROE._base_manager.none()

    @requires_permission(ROE_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_roe_amend",
        summary="Start an amended ROE (a draft copy with block 2) of a submitted ROE",
        request=None,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return _act("amend", request, public_id)


class ROESummaryView(APIView):
    queryset = ROE._base_manager.none()

    @requires_permission(ROE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_roe_summary_pdf",
        summary="The printable ROE summary (PDF, SIN masked)",
        responses={200: OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> HttpResponse:
        roe = _roe(public_id)
        locale = request.query_params.get("locale") or None
        response = HttpResponse(summary_pdf(roe, locale), content_type="application/pdf")
        name = file_name([roe]).replace(".xml", "_summary.pdf")
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response


def _xml_response(roes: list[ROE]) -> HttpResponse:
    if any(not validate(r).valid for r in roes):
        return _incomplete([r for r in roes if not validate(r).valid])
    response = HttpResponse(build_xml(roes, actor=acting_user()), content_type="application/xml")
    response["Content-Disposition"] = f'attachment; filename="{file_name(roes)}"'
    response["Cache-Control"] = "no-store"
    return response


class ROEExportView(APIView):
    queryset = ROE._base_manager.none()

    @requires_permission(ROE_EXPORT.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll.roe.generate_xml",
        summary="The ROE Web XML of one ROE (holds the full SIN)",
        responses={200: OpenApiTypes.BINARY, 400: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> HttpResponse:
        return _xml_response([_roe(public_id)])


class ROEBulkExportView(APIView):
    queryset = ROE._base_manager.none()

    @requires_permission(ROE_EXPORT.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll.roe.generate_bulk_xml",
        summary="The ROE Web bulk XML of ?ids=<id>,<id> (holds full SINs)",
        responses={200: OpenApiTypes.BINARY, 400: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> HttpResponse:
        ids = [i for i in (request.query_params.get("ids") or "").split(",") if i.strip()]
        if not ids:
            raise serializers.ValidationError({"ids": [_("Choose at least one ROE.")]})
        roes = []
        for public_id in ids:
            try:
                roes.append(_roe(public_id.strip()))
            except DjangoValidationError:
                raise NotFound(
                    _("There's no Record of Employment with this id in this organisation.")
                ) from None
        return _xml_response(roes)
