"""Employee self-service for the mobile app (Y-03-T03), under ``/api/v1/me/employee/``.

The M-06 web self-service (``numo9.people.me_api``, ``/api/v1/o/<org>/me/…``) already exposes
what the employee app needs, scoped to the signed-in person's own worker (``SelfServiceScope``:
another employee's id → 404 ``self_service.not_found``, a person without a link → 404
``self_service.not_linked``, a terminated employee reads pay stubs, slips and ``me`` until the end
of their access period and every write — and the other sections — answers 403
``self_service.ended`` naming the last day). The mobile routes **reuse those views** with the
organisation taken from the ``X-Numo9-Org`` header (``TenantContextMiddleware``) instead of the
URL, and add only what the app needs on top:

- **masking** — bank accounts are shown with their last **three** digits (``•••123``) and the SIN
  is **never** returned (the web profile's masked ``sin`` is dropped): profile, pay stub detail;
- **slips** — ``years``: every tax year with pay or slips, each with ``available_by`` (the CRA
  deadline, last day of February of the next year) and whether a slip was issued; each slip has
  ``amended`` and ``available_by``; ``?year=`` filter;
- **leave** — ``GET leave/requests`` (your requests, ``?status=``);
- **expense claims** — ``PATCH claims/<id>`` (your draft or rejected claim), ``POST
  claims/<id>/resubmit`` (a rejected claim, after editing), ``GET claims/mileage-rate`` (the CRA
  per-km rate in force on ``?date=``, its tiers, and your kilometres already claimed this year);
- distinct ``operation_id``s (``mobile_me_*``) and the ``X-Numo9-Org`` header parameter in the
  OpenAPI document (the mobile client is generated from it).

Leave previews (``leave/preview``) count working days without weekends and the provincial
statutory holidays of the employee's jurisdiction (M-03 ``working_days`` + N-13 holidays).
"""

from __future__ import annotations

import copy
import datetime as dt
import re
from collections.abc import Callable
from typing import Any, TypeVar

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils.translation import gettext_lazy as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    extend_schema,
    extend_schema_view,
    inline_serializer,
)
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.i18n.errors import api_error, define
from numo9.purchases.expense_api import MileageRateView
from numo9.rbac.drf import requires_permission
from numo9.tenancy.middleware import ORG_HEADER

from . import me_api as web
from .models import Worker
from .self_service import SelfServiceScope

S = serializers
F = TypeVar("F", bound=Callable[..., Any])


def _many(child: Any, **kw: Any) -> S.ListField:
    """A list of ``child`` (a fresh copy: a field instance is bound to one parent only)."""
    return S.ListField(child=copy.deepcopy(child), **kw)


ORG = OpenApiParameter(
    ORG_HEADER,
    str,
    location=OpenApiParameter.HEADER,
    required=True,
    description="Public id (UUID) of the active organisation.",
)
DOT = "•••"

NOT_REJECTED = define(
    "self_service.claim_not_rejected",
    _("Only a rejected claim can be sent again. Submit a draft claim instead."),
    status.HTTP_409_CONFLICT,
)


# ---- masking -------------------------------------------------------------------------------------


def last3(masked: Any) -> Any:
    """``•••• 4521`` → ``•••521`` (the app shows three digits); other values unchanged."""
    if not isinstance(masked, str) or not masked:
        return masked
    digits = re.sub(r"\D", "", masked)
    return f"{DOT}{digits[-3:]}" if digits else masked


def assignment_fields(worker: Worker, day: dt.date | None = None) -> dict[str, str | None]:
    """Position, department and manager of the worker's primary assignment today (Y-03-T22)."""
    from .assignments import primary_on

    found = primary_on(worker, day or web._today())
    if found is None:
        return {"position": None, "department": None, "manager": None}
    position = found.position
    return {
        "position": position.title if position is not None else None,
        "department": position.department.name
        if position is not None and position.department is not None
        else None,
        "manager": found.manager.display_name if found.manager is not None else None,
    }


def mobile_profile(body: dict[str, Any], worker: Worker | None = None) -> dict[str, Any]:
    """The web profile without the SIN, bank numbers to three digits, plus the assignment."""
    body = {k: v for k, v in body.items() if k != "sin"}
    if worker is not None:
        body.update(assignment_fields(worker))
    deposit = dict(body.get("direct_deposit") or {})
    deposit["account"] = last3(deposit.get("account"))
    deposit["pending"] = last3(deposit.get("pending"))
    body["direct_deposit"] = deposit
    changes = []
    for change in body.get("changes") or []:
        values = dict(change.get("values") or {})
        if "account" in values:
            values["account"] = last3(values["account"])
        changes.append({**change, "values": values})
    body["changes"] = changes
    return body


# ---- schema shapes -------------------------------------------------------------------------------


def _obj(component: str, /, allow_null: bool = False, **fields: Any) -> Any:
    return inline_serializer(name=component, fields=fields, allow_null=allow_null)


def _money(**kw: Any) -> S.CharField:
    return S.CharField(allow_null=True, help_text="Decimal string, 2 places.", **kw)


FREE = S.DictField(help_text="See the web self-service API (same body).")

StubRef = _obj(
    "MobileStubRef",
    allow_null=True,
    id=S.UUIDField(),
    version=S.IntegerField(),
    reissued=S.BooleanField(),
    reason=S.CharField(),
    generated_at=S.DateTimeField(allow_null=True),
    language=S.CharField(),
)
STUB_ROW_FIELDS: dict[str, Any] = {
    "id": S.UUIDField(),
    "pay_date": S.DateField(),
    "period_start": S.DateField(allow_null=True),
    "period_end": S.DateField(allow_null=True),
    "run_type": S.CharField(),
    "run_type_label": S.CharField(),
    "run_number": S.CharField(),
    "gross": _money(),
    "benefits": _money(),
    "deductions": _money(),
    "net": _money(),
    "hours": _money(),
    "stub": StubRef,
    "pdf_available": S.BooleanField(),
}
StubRow = _obj("MobilePayStub", **STUB_ROW_FIELDS)
StubItem = _obj(
    "MobilePayStubItem",
    code=S.CharField(),
    kind=S.CharField(),
    label=S.CharField(),
    quantity=_money(),
    rate=S.CharField(allow_null=True),
    amount=_money(),
)
StubDetail = _obj(
    "MobilePayStubDetail",
    **{
        **STUB_ROW_FIELDS,
        "earnings": _many(StubItem),
        "benefits": _many(StubItem),
        "deductions": _many(StubItem),
        "reimbursements": _many(StubItem),
        "totals": _obj("MobilePayStubTotals", benefits=_money(), deductions=_money()),
        "year_to_date": _obj(
            "MobilePayStubYtd",
            year=S.IntegerField(),
            gross=_money(),
            net=_money(),
            deductions=_money(),
            statutory=S.DictField(child=_money(), help_text="CPP, CPP2, EI, QPP, QPIP, taxes…"),
            by_code=S.DictField(
                child=S.DictField(child=_money()),
                help_text="Item kind → code → year-to-date amount (the YTD column).",
            ),
        ),
        "employer_contributions": _many(StubItem),
        "deposit": S.CharField(help_text="Masked: •••123, or empty (cheque)."),
        "pay_method": S.CharField(),
    },
)
StubList = _obj(
    "MobilePayStubList",
    years=_many(S.IntegerField()),
    results=_many(StubRow),
)
SignedLink = _obj(
    "MobileSignedPdf",
    url=S.URLField(),
    expires_at=S.DateTimeField(),
    name=S.CharField(),
    version=S.IntegerField(required=False),
)
SLIP_FIELDS: dict[str, Any] = {
    "id": S.UUIDField(),
    "tax_year": S.IntegerField(),
    "slip_type": S.CharField(help_text="t4, t4a, rl1"),
    "report_type": S.ChoiceField(choices=["original", "amended", "cancelled"]),
    "amended": S.BooleanField(),
    "province": S.CharField(),
    "issued_at": S.DateTimeField(allow_null=True),
    "available_by": S.DateField(),
    "pdf_available": S.BooleanField(),
}
SlipRow = _obj("MobileSlip", **SLIP_FIELDS)
SlipList = _obj(
    "MobileSlipList",
    years=_many(
        _obj(
            "MobileSlipYear",
            tax_year=S.IntegerField(),
            available_by=S.DateField(),
            issued=S.BooleanField(),
            slips=_many(SlipRow),
        )
    ),
    results=_many(SlipRow),
)
SlipDetail = _obj(
    "MobileSlipDetail",
    **SLIP_FIELDS,
    boxes=S.DictField(help_text="Box number → value as issued."),
    box_labels=S.DictField(child=S.CharField()),
)
MileageRate = _obj(
    "MobileMileageRate",
    date=S.DateField(),
    region=S.CharField(),
    first_tier_rate=S.CharField(help_text="$ per km up to the threshold (CRA)."),
    second_tier_rate=S.CharField(),
    tier_threshold_km=S.IntegerField(),
    year_to_date_km=S.CharField(),
)
Profile = _obj(
    "MobileEmployeeProfile",
    id=S.UUIDField(),
    name=S.CharField(),
    legal_name=S.CharField(),
    preferred_name=S.CharField(),
    legal_first_name=S.CharField(),
    legal_last_name=S.CharField(),
    employee_number=S.CharField(),
    type=S.CharField(),
    status=S.CharField(),
    language=S.CharField(),
    hire_date=S.DateField(allow_null=True),
    termination_date=S.DateField(allow_null=True),
    position=S.CharField(allow_null=True, help_text="Title of your primary position today."),
    department=S.CharField(allow_null=True),
    manager=S.CharField(allow_null=True, help_text="Your manager's name (no other detail)."),
    email=S.CharField(),
    phone=S.CharField(),
    address=S.DictField(child=S.CharField(allow_blank=True)),
    emergency_contact=S.DictField(child=S.CharField(allow_blank=True)),
    province_of_employment=S.CharField(),
    pay_method=S.CharField(),
    direct_deposit=_obj(
        "MobileDirectDeposit",
        account=S.CharField(help_text="•••123, or empty."),
        status=S.CharField(),
        pending=S.CharField(allow_null=True),
    ),
    td1=FREE,
    approvals=S.DictField(child=S.BooleanField()),
    next_effective=S.DateField(allow_null=True),
    changes=_many(S.DictField()),
)
LIST = OpenApiTypes.OBJECT


def _schema(op: str, **kwargs: Any) -> Callable[[F], F]:
    parameters = [ORG, *kwargs.pop("parameters", [])]
    kwargs.setdefault("responses", {200: LIST})
    decorator: Callable[[F], F] = extend_schema(
        operation_id=f"mobile_me_{op}", parameters=parameters, **kwargs
    )
    return decorator


def _entry_serializer() -> Any:
    from numo9.timesheets.api import EntrySerializer

    return EntrySerializer


def _claim_serializer() -> Any:
    from numo9.purchases.expense_api import ClaimSerializer

    return ClaimSerializer


def _mobile(base: type[APIView], **methods: Any) -> type[APIView]:
    """``base`` mounted for the app: same handlers, the app's operation ids and the header."""
    view = type(f"Mobile{base.__name__}", (base,), {"__module__": __name__})
    decorated: type[APIView] = extend_schema_view(**methods)(view)
    return decorated


# ---- pass-through views (same handlers as M-06) --------------------------------------------------

Me = _mobile(web.MeView, get=_schema("get", summary="Who you are here, your access and home cards"))
PayStubList = _mobile(web.PayStubListView, get=_schema("pay_stubs_list", responses={200: StubList}))
PayStubPdf = _mobile(
    web.PayStubPdfView, get=_schema("pay_stub_pdf", responses={200: SignedLink, 404: LIST})
)
SlipPdf = _mobile(web.SlipPdfView, get=_schema("slip_pdf", responses={200: SignedLink, 404: LIST}))
LeaveRequestCancel = _mobile(web.LeaveRequestCancelView, post=_schema("leave_request_cancel"))
ClaimSubmit = _mobile(web.ClaimSubmitView, post=_schema("claim_submit"))
Timesheet = _mobile(
    web.TimesheetDetailView,
    get=_schema("timesheet_get"),
    patch=_schema("timesheet_update", request=_entry_serializer()),
    delete=_schema("timesheet_delete", responses={204: None}),
)
TimesheetSubmit = _mobile(web.TimesheetSubmitView, post=_schema("timesheets_submit"))


# ---- views with the app's additions --------------------------------------------------------------


def employer_items(line: Any) -> list[dict[str, Any]]:
    """The employer's contributions on this pay (CPP / EI employer share, EHT…): information only,
    never part of the employee's pay (Y-03-T06)."""
    from numo9.payroll.run_models import PayItemKind, PayRunItem

    rows = (
        PayRunItem.objects.filter(line=line, kind=PayItemKind.EMPLOYER)
        .select_related("item_type")
        .order_by("sort", "id")
    )
    return [web._item_body(item) for item in rows]


def ytd_by_code(line: Any) -> dict[str, dict[str, str | None]]:
    """Year to date per item kind and code — the stub's YTD column (posted lines of the calendar
    year up to this pay date, the same lines as ``year_to_date``)."""
    from django.db.models import Sum

    from numo9.payroll.run_models import PayRunItem

    run = line.run
    year_lines = web._stub_lines(line.worker).filter(
        run__pay_date__year=run.pay_date.year, run__pay_date__lte=run.pay_date
    )
    totals = (
        PayRunItem.objects.filter(line__in=year_lines.values("pk"))
        .values("kind", "code")
        .annotate(total=Sum("amount"))
        .order_by("kind", "code")
    )
    found: dict[str, dict[str, str | None]] = {}
    for row in totals:
        found.setdefault(row["kind"], {})[row["code"]] = web._money(row["total"])
    return found


class PayStubDetail(web.PayStubDetailView):
    @requires_permission(web.MEMBER)
    @requires_feature(web.PAY_READ)
    @_schema("pay_stub_get", responses={200: StubDetail})
    def get(self, request: Request, org: Any = None, public_id: Any = None) -> Response:
        body = super().get(request, org, public_id).data
        body["deposit"] = last3(body.get("deposit"))
        line = self.own(request, web._stub_lines(self.self_worker(request)), public_id)
        body["employer_contributions"] = employer_items(line)
        body["year_to_date"] = {**body["year_to_date"], "by_code": ytd_by_code(line)}
        return Response(body)


def available_by(tax_year: int) -> dt.date:
    """The last day of February of the next year (CRA slip deadline)."""
    return dt.date(tax_year + 1, 3, 1) - dt.timedelta(days=1)


def mobile_slip(slip: Any) -> dict[str, Any]:
    row = web.slip_row(slip)
    return {
        **row,
        "amended": row["report_type"] == "amended",
        "available_by": available_by(row["tax_year"]),
    }


def _pay_years(worker: Worker) -> set[int]:
    return {d.year for d in web._stub_lines(worker).values_list("run__pay_date", flat=True)}


class SlipListView(SelfServiceScope, APIView):
    allow_terminated = True

    @requires_permission(web.MEMBER)
    @requires_feature(web.PAY_READ)
    @_schema(
        "slips_list",
        summary="Your T4 / T4A / RL-1 slips by tax year, with when each year's are due",
        parameters=[OpenApiParameter("year", OpenApiTypes.INT)],
        responses={200: SlipList},
    )
    def get(self, request: Request, org: Any = None) -> Response:
        worker = self.self_worker(request)
        slips = [
            mobile_slip(s)
            for s in web.SLIP_SOURCE[0](worker)
            .select_related("slip_year")
            .order_by("-slip_year__tax_year", "slip_type", "id")
        ]
        years = sorted(_pay_years(worker) | {s["tax_year"] for s in slips}, reverse=True)
        year = str(request.query_params.get("year") or "")
        if year.isdigit():
            years = [y for y in years if y == int(year)]
            slips = [s for s in slips if s["tax_year"] == int(year)]
        by_year = [
            {
                "tax_year": y,
                "available_by": available_by(y),
                "issued": any(s["tax_year"] == y for s in slips),
                "slips": [s for s in slips if s["tax_year"] == y],
            }
            for y in years
        ]
        return Response({"years": by_year, "results": slips})


class SlipDetailView(web.SlipDetailView):
    @requires_permission(web.MEMBER)
    @requires_feature(web.PAY_READ)
    @_schema("slip_get", responses={200: SlipDetail})
    def get(self, request: Request, org: Any = None, public_id: Any = None) -> Response:
        body = super().get(request, org, public_id).data
        body["amended"] = body.get("report_type") == "amended"
        body["available_by"] = available_by(int(body["tax_year"]))
        return Response(body)


# ---- leave ---------------------------------------------------------------------------------------

LEAVE_DOCUMENT = define(
    "self_service.leave_document",
    _("This attachment isn't one of your uploaded files. Upload it again."),
    status.HTTP_400_BAD_REQUEST,
)
LEAVE_IN_PROGRESS = define(
    "self_service.leave_in_progress",
    _("This request is still being sent. Try again in a few seconds."),
    status.HTTP_409_CONFLICT,
)
#: How long a leave request's ``Idempotency-Key`` is remembered (the send queue's retry window).
IDEMPOTENCY_TTL = 24 * 3600
LEAVE_RECORD = "leave.LeaveRequest"


def leave_year(raw: Any, today: dt.date) -> dt.date:
    """The balance date of ``?year=``: 31 December of a past year, today for this year (a future
    year is refused — balances are never forecast)."""
    text = str(raw or "")
    if not text:
        return today
    if not text.isdigit() or not 2000 <= int(text) <= today.year:
        raise serializers.ValidationError({"year": [_("Choose this year or an earlier one.")]})
    year = int(text)
    return today if year == today.year else dt.date(year, 12, 31)


class Leave(web.LeaveView):
    @requires_permission(web.MEMBER)
    @requires_feature(web.LEAVE_READ)
    @_schema(
        "leave",
        summary="Your balances (at the end of ?year=), leave types, requests",
        parameters=[OpenApiParameter("year", OpenApiTypes.INT)],
    )
    def get(self, request: Request, org: Any = None) -> Response:
        from numo9.leave import accrual
        from numo9.leave.api import balance_row, policy_body, request_body
        from numo9.leave.models import NO_BALANCE_TYPES

        today = web._today()
        day = leave_year(request.query_params.get("year"), today)
        worker = self.self_worker(request)
        policies = accrual.policies_for(worker, day)
        balances = [
            balance_row(worker, p, day, detail=True)
            for p in policies
            if p.leave_type not in NO_BALANCE_TYPES
        ]
        rows = web._own_requests(self, request).order_by("-start_date", "-id")[: web.REQUEST_LIMIT]
        hired = worker.hire_date.year if worker.hire_date else today.year
        return Response(
            {
                "as_of": day,
                "year": day.year,
                "years": list(range(today.year, max(hired, today.year - 6) - 1, -1)),
                "policies": [policy_body(p) for p in policies],
                "balances": balances,
                "requests": [request_body(r, request.user) for r in rows],
            }
        )


def leave_checks(
    view: SelfServiceScope, request: Request, start: dt.date, end: dt.date, exclude: Any = None
) -> list[dict[str, Any]]:
    """What the app checks before sending (Y-03-T12), beside the balance ``verdict``:
    ``leave.request.overlap`` (``fix``: submit refuses it) with the overlapping requests, and
    ``leave.request.past_dated`` (``check``: allowed, the approver sees the dates)."""
    from numo9.leave.models import RequestStatus

    checks: list[dict[str, Any]] = []
    overlapping = (
        web._own_requests(view, request)
        .filter(
            status__in=[RequestStatus.SUBMITTED, RequestStatus.APPROVED],
            start_date__lte=end,
            end_date__gte=start,
        )
        .order_by("start_date", "id")
    )
    if exclude is not None:
        overlapping = overlapping.exclude(pk=exclude.pk)
    rows = list(overlapping[:5])
    if rows:
        checks.append(
            {
                "code": "leave.request.overlap",
                "verdict": "fix",
                "requests": [
                    {
                        "id": str(r.public_id),
                        "start_date": r.start_date,
                        "end_date": r.end_date,
                        "status": r.status,
                        "policy": r.policy.name,
                    }
                    for r in rows
                ],
            }
        )
    if start < web._today():
        checks.append({"code": "leave.request.past_dated", "verdict": "check"})
    return checks


class LeavePreview(web.LeavePreviewView):
    @requires_permission(web.MEMBER)
    @requires_feature(web.LEAVE_READ)
    @_schema(
        "leave_preview",
        summary="Working days (no weekends, no stat holidays), balance, overlap / past checks",
        parameters=[
            OpenApiParameter("policy", OpenApiTypes.UUID, required=True),
            OpenApiParameter("start_date", OpenApiTypes.DATE, required=True),
            OpenApiParameter("end_date", OpenApiTypes.DATE, required=True),
            OpenApiParameter("starts_afternoon", OpenApiTypes.BOOL),
            OpenApiParameter("ends_morning", OpenApiTypes.BOOL),
            OpenApiParameter("hours", OpenApiTypes.NUMBER),
            OpenApiParameter("exclude", OpenApiTypes.UUID, description="Your request being edited"),
        ],
    )
    def get(self, request: Request, org: Any = None) -> Response:
        body = dict(super().get(request, org).data)
        exclude = None
        if request.query_params.get("exclude"):
            exclude = self.own(
                request, web._own_requests(self, request), request.query_params["exclude"]
            )
        body["checks"] = leave_checks(self, request, body["start_date"], body["end_date"], exclude)
        return Response(body)


def _attachments(row: Any) -> list[dict[str, Any]]:
    from numo9.files.attachments import attachments_of

    return [
        {"id": str(a.document.public_id), "name": a.document.name}
        for a in attachments_of(LEAVE_RECORD, row.public_id)
    ]


def _attach(request: Request, row: Any, ids: list[Any]) -> None:
    """Attach your own uploaded documents (``me/uploads``) to your request."""
    from numo9.files.attachments import attach
    from numo9.files.models import Document

    for public_id in ids:
        document = Document.objects.filter(
            public_id=public_id, created_by=request.user, deleted_at__isnull=True
        ).first()
        if document is None:
            raise api_error(LEAVE_DOCUMENT)
        attach(document, LEAVE_RECORD, row.public_id, user=request.user)


class LeaveCreateInput(web.LeaveInput):
    attachments = S.ListField(child=S.UUIDField(), required=False, default=list, max_length=5)


class LeaveRequest(web.LeaveRequestDetailView):
    @requires_permission(web.MEMBER)
    @requires_feature(web.LEAVE_READ)
    @_schema("leave_request_get")
    def get(self, request: Request, org: Any = None, public_id: Any = None) -> Response:
        body = dict(super().get(request, org, public_id).data)
        row = self.own(request, web._own_requests(self, request), public_id)
        body["attachments"] = _attachments(row)
        return Response(body)


class LeaveRequests(web.LeaveRequestListView):
    @requires_permission(web.MEMBER)
    @requires_feature(web.LEAVE_READ)
    @_schema(
        "leave_requests_list",
        parameters=[OpenApiParameter("status", str, description="Comma-separated statuses")],
    )
    def get(self, request: Request, org: Any = None) -> Response:
        from numo9.leave.api import request_body

        rows = web._own_requests(self, request)
        wanted = [s for s in str(request.query_params.get("status") or "").split(",") if s]
        if wanted:
            rows = rows.filter(status__in=wanted)
        rows = rows.order_by("-start_date", "-id")[: web.REQUEST_LIMIT]
        return Response({"results": [request_body(r, request.user) for r in rows]})

    @requires_permission(web.MEMBER)
    @requires_feature(web.LEAVE_WRITE)
    @_schema(
        "leave_request_create",
        request=LeaveCreateInput,
        responses={201: LIST},
        summary="Ask for time off; the same Idempotency-Key never makes a second request",
    )
    def post(self, request: Request, org: Any = None) -> Response:
        """``Idempotency-Key`` (the app's send queue sends one per draft, on every retry): the
        request made with that key is answered again instead of a second one."""
        from django.core.cache import cache

        from numo9.leave.api import request_body

        self.self_worker(request)
        incoming = LeaveCreateInput(data=request.data)
        incoming.is_valid(raise_exception=True)
        documents = list(incoming.validated_data.get("attachments") or [])
        key = (request.headers.get("Idempotency-Key") or "").strip()[:255]
        slot = f"mobile-leave-request:{request.user.pk}:{key}" if key else ""
        if slot and not cache.add(slot, "", IDEMPOTENCY_TTL):
            made = cache.get(slot)
            if not made:
                raise api_error(LEAVE_IN_PROGRESS)
            row = self.own(request, web._own_requests(self, request), made)
            body = request_body(row, request.user)
            body["attachments"] = _attachments(row)
            return Response(
                body, status=status.HTTP_201_CREATED, headers={"Idempotent-Replayed": "true"}
            )
        try:
            with transaction.atomic():
                response = super().post(request, org)
                row = self.own(request, web._own_requests(self, request), response.data["id"])
                _attach(request, row, documents)
        except BaseException:
            if slot:
                cache.delete(slot)
            raise
        if slot:
            cache.set(slot, str(row.public_id), IDEMPOTENCY_TTL)
        body = dict(response.data)
        body["attachments"] = _attachments(row)
        return Response(body, status=status.HTTP_201_CREATED)


# ---- the send queue's creates: one record per Idempotency-Key ------------------------------------


def idempotent_create(
    request: Request, kind: str, create: Callable[[], Response], replay: Callable[[str], Response]
) -> Response:
    """Create once per ``Idempotency-Key`` (the app's send queue sends the same key on every
    retry, Y-03-T15 / T21): a repeated key answers the record made the first time
    (``Idempotent-Replayed: true``) instead of making a second one; a key still being processed →
    409 ``self_service.leave_in_progress`` (retryable). ``create`` answers 201 with ``id``."""
    from django.core.cache import cache

    key = (request.headers.get("Idempotency-Key") or "").strip()[:255]
    if not key:
        return create()
    slot = f"mobile-{kind}:{request.user.pk}:{key}"
    if not cache.add(slot, "", IDEMPOTENCY_TTL):
        made = cache.get(slot)
        if not made:
            raise api_error(LEAVE_IN_PROGRESS)
        response = replay(made)
        response["Idempotent-Replayed"] = "true"
        return response
    try:
        response = create()
    except BaseException:
        cache.delete(slot)
        raise
    if response.status_code == status.HTTP_201_CREATED and isinstance(response.data, dict):
        cache.set(slot, str(response.data["id"]), IDEMPOTENCY_TTL)
    else:
        cache.delete(slot)  # refused: the next attempt may succeed
    return response


# ---- expense claims ------------------------------------------------------------------------------


def reimbursements(claims: list[Any]) -> dict[int, dict[str, Any]]:
    """When each claim is (or is due to be) reimbursed (Y-03-T14), from its reimbursement bill:
    ``reimbursed_on`` — the last posted payment's date once the bill is paid; else
    ``reimbursement_due`` — the bill's due date once the claim is approved."""
    from django.db.models import Max

    from numo9.purchases.models import BillPayment, BillPaymentStatus, BillStatus

    bills = {c.bill_id for c in claims if c.bill_id}
    paid_on = dict(
        BillPayment.objects.filter(bill_id__in=bills, status=BillPaymentStatus.POSTED)
        .values("bill_id")
        .annotate(last=Max("date"))
        .values_list("bill_id", "last")
    )
    found: dict[int, dict[str, Any]] = {}
    for claim in claims:
        bill = claim.bill if claim.bill_id else None
        if bill is None:
            found[claim.pk] = {"reimbursed_on": None, "reimbursement_due": None}
        elif bill.status == BillStatus.PAID:
            last = paid_on.get(bill.pk) or bill.updated_at.date()
            found[claim.pk] = {"reimbursed_on": last, "reimbursement_due": None}
        else:
            found[claim.pk] = {"reimbursed_on": None, "reimbursement_due": bill.due_date}
    return found


def _with_reimbursement(view: SelfServiceScope, request: Request, rows: list[Any]) -> list[Any]:
    ids = [r["id"] for r in rows]
    claims = list(web._own_claims(view, request).filter(public_id__in=ids))
    by_id = {str(c.public_id): c for c in claims}
    dates = reimbursements(claims)
    empty = {"reimbursed_on": None, "reimbursement_due": None}
    return [{**r, **(dates[by_id[r["id"]].pk] if r["id"] in by_id else empty)} for r in rows]


class Claims(web.ClaimListView):
    @requires_permission(web.MEMBER)
    @requires_feature(web.CLAIMS_READ)
    @_schema("claims_list", parameters=[OpenApiParameter("status", str)])
    def get(self, request: Request, org: Any = None) -> Response:
        body = dict(super().get(request, org).data)
        body["results"] = _with_reimbursement(self, request, list(body["results"]))
        return Response(body)

    @requires_permission(web.EXPENSES_OWN)
    @requires_feature(web.CLAIMS_WRITE)
    @_schema(
        "claims_create",
        request=_claim_serializer(),
        responses={201: LIST},
        summary="Create a claim; the same Idempotency-Key never makes a second one",
    )
    def post(self, request: Request, org: Any = None) -> Response:
        self.self_worker(request)  # a terminated employee: 403 before anything

        def replay(made: str) -> Response:
            return Response(_claim_body(self, request, made), status=status.HTTP_201_CREATED)

        return idempotent_create(
            request, "claim", lambda: super(Claims, self).post(request, org), replay
        )


def _claim_body(view: SelfServiceScope, request: Request, public_id: Any) -> dict[str, Any]:
    from numo9.purchases.expense_api import claim_detail

    claim = view.own(request, web._own_claims(view, request), public_id)
    return {**claim_detail(claim, request.user), **reimbursements([claim])[claim.pk]}


def _update_claim(view: SelfServiceScope, request: Request, claim: Any) -> Any:
    """Save the edited claim (the E-04 editor's rules: your own draft or rejected claim)."""
    from numo9.purchases.expense_api import ClaimSerializer, _resolve_lines, _save
    from numo9.purchases.models import ExpenseClaim

    incoming = ClaimSerializer(data=request.data)
    incoming.is_valid(raise_exception=True)
    values = dict(incoming.validated_data)
    values.pop("claimant", None)  # always you
    lines = _resolve_lines(values["lines"], request.user)
    with transaction.atomic():
        locked = ExpenseClaim._base_manager.select_for_update().get(pk=claim.pk)
        _save(locked, values, lines)
    return view.own(request, web._own_claims(view, request), claim.public_id)


class Claim(web.ClaimDetailView):
    @requires_permission(web.MEMBER)
    @requires_feature(web.CLAIMS_READ)
    @_schema("claim_get")
    def get(self, request: Request, org: Any = None, public_id: Any = None) -> Response:
        return Response(_claim_body(self, request, public_id))

    @requires_permission(web.EXPENSES_OWN)
    @requires_feature(web.CLAIMS_WRITE)
    @_schema(
        "claim_update", request=_claim_serializer(), summary="Edit your draft or rejected claim"
    )
    def patch(self, request: Request, org: Any = None, public_id: Any = None) -> Response:
        from numo9.purchases.expense_api import may_edit

        claim = self.own(request, web._own_claims(self, request), public_id)
        if not may_edit(claim, request.user):
            return Response(
                {
                    "code": "purchases.expense.not_editable",
                    "detail": _("Only your own draft or rejected claims can be edited."),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        _update_claim(self, request, claim)
        return Response(_claim_body(self, request, public_id))


class ClaimResubmit(SelfServiceScope, APIView):
    self_owner, self_field = "user", "claimant"

    @requires_permission(web.EXPENSES_OWN)
    @requires_feature(web.CLAIMS_WRITE)
    @_schema("claim_resubmit", request=None, summary="Send a rejected claim again")
    def post(self, request: Request, public_id: Any, org: Any = None) -> Response:
        from numo9.i18n.errors import api_error
        from numo9.purchases.expense_api import _refused
        from numo9.purchases.expense_claims import ExpenseClaimRefused, submit
        from numo9.purchases.models import ExpenseClaimStatus

        claim = self.own(request, web._own_claims(self, request), public_id)
        if claim.status != ExpenseClaimStatus.REJECTED:
            raise api_error(NOT_REJECTED)
        try:
            submit(claim, request.user)
        except (ExpenseClaimRefused, DjangoValidationError) as error:
            return _refused(error)
        return Response(_claim_body(self, request, public_id))


class ClaimMileageRate(SelfServiceScope, MileageRateView):
    """The E-04 mileage rate (CRA per-km table) for your own claims."""

    self_owner, self_field = "user", "claimant"

    @requires_permission(web.EXPENSES_OWN)
    @requires_feature(web.CLAIMS_READ)
    @_schema(
        "claims_mileage_rate",
        parameters=[OpenApiParameter("date", OpenApiTypes.DATE), OpenApiParameter("claim", str)],
        responses={200: MileageRate},
    )
    def get(self, request: Request, org: Any = None) -> Response:
        return super().get(request, org)


class Timesheets(web.TimesheetListView):
    @requires_permission(web.MEMBER)
    @requires_feature(web.TIME_READ)
    @_schema(
        "timesheets_list",
        summary="Your entries of a week, with totals",
        parameters=[
            OpenApiParameter("from", OpenApiTypes.DATE),
            OpenApiParameter("to", OpenApiTypes.DATE),
        ],
    )
    def get(self, request: Request, org: Any = None) -> Response:
        return super().get(request, org)

    @requires_permission(web.TIME_OWN)
    @requires_feature(web.TIME_WRITE)
    @_schema(
        "timesheets_create",
        request=_entry_serializer(),
        responses={201: LIST},
        summary="Add a time entry; the same Idempotency-Key never makes a second one",
    )
    def post(self, request: Request, org: Any = None) -> Response:
        from numo9.timesheets.api import entry_body

        self.self_worker(request)

        def replay(made: str) -> Response:
            entry = self.own(request, web._own_entries(self, request), made)
            return Response(entry_body(entry, request.user, False), status=status.HTTP_201_CREATED)

        return idempotent_create(
            request, "time-entry", lambda: super(Timesheets, self).post(request, org), replay
        )


class ProfileView(web.ProfileView):
    @requires_permission(web.MEMBER)
    @requires_feature(web.HR_READ)
    @_schema("profile_get", responses={200: Profile})
    def get(self, request: Request, org: Any = None) -> Response:
        worker = self.self_worker(request)
        return Response(mobile_profile(web.profile_body(worker), worker))

    @requires_permission(web.MEMBER)
    @requires_feature(web.HR_WRITE)
    @_schema("profile_update", request=web.ProfileInput, responses={200: Profile})
    def patch(self, request: Request, org: Any = None) -> Response:
        response = super().patch(request, org)
        if response.status_code != 200:
            return response
        return Response(mobile_profile(dict(response.data), self.self_worker(request)))


__all__ = ["available_by", "last3", "mobile_profile"]
