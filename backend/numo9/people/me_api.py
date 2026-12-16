"""Employee self-service API (M-06-T03), under ``/api/v1/o/<org>/me/``.

The dedicated namespace of the M-06 card ("data exposure → dedicated namespace + sweep in CI"):
every view is a ``SelfServiceScope`` (``numo9.people.self_service``) — rows are filtered by the
signed-in person's **own** worker through the explicit worker ↔ user link, never by an id sent by
the client; another worker's id is a 404 (``self_service.not_found``), a person without a link a
404 ``self_service.not_linked``. The organisation is the one of the URL (the card's
``/api/v1/me/`` lives under ``o/<org>/`` like every business route: the tenant middleware, RLS
and the router sweep need it; an employee of two organisations switches organisation).

- ``me`` — ``GET`` who you are here (worker name, number, language, status), your access
  (``full`` / ``read_only`` until a date / ``none``), whether the first-login tour is done, which
  sections the organisation's package includes, and the home cards (M-06-T06): latest pay,
  vacation balance, documents (slips, policies to acknowledge), claims, this week's time;
- ``me/pay-stubs`` — ``GET`` your lines of **posted** pay runs (voided runs never), newest pay
  date first (``year`` filter); ``me/pay-stubs/<id>`` — ``GET`` one stub: earnings, taxable
  benefits, deductions (statutory included), reimbursements, totals = the register's line figures,
  year to date (posted lines of the calendar year up to the pay date), masked bank;
  each row carries the issued N-05 stub of the line (``numo9.payroll.stubs.current_stubs``:
  current, ready version — ``stub`` with its version, re-issue reason, when it was made);
  ``me/pay-stubs/<id>/pdf`` — a 5-minute signed URL of that stub's PDF (``{url, expires_at,
  name, version}``, ``?download=1`` as an attachment) from the source N-05 registers
  (``register_stub_pdf`` → ``stubs.stub_file_url``), 404 ``self_service.stub_pdf_unavailable``
  while the line has no ready stub;
- ``me/slips`` — ``GET`` your slips: the T4, T4A and RL-1 your employer **issued** to you
  (N-08-T18 ``register_slip_source`` — before that, current slips of generated years);
  ``me/slips/<id>`` — the boxes as issued; ``me/slips/<id>/pdf`` — a signed URL of the employee
  copy (``register_slip_pdf``; 404 ``self_service.slip_pdf_unavailable`` for an RL-1). No SIN,
  ever;
- ``me/leave`` — ``GET`` your balances, the leave types you may request and your requests;
  ``me/leave/requests`` — ``POST`` a request for yourself (submitted at once by default; the M-03
  routing and notifications apply); ``me/leave/requests/<id>`` — ``GET``;
  ``me/leave/requests/<id>/cancel`` — ``POST``; ``me/leave/preview`` — ``GET`` the live balance
  preview of the M-03 request modal for yourself;
- ``me/claims`` — ``GET`` your expense claims / ``POST`` a draft (you are the claimant);
  ``me/claims/<id>`` — ``GET``; ``me/claims/<id>/submit`` — ``POST`` (receipt photos use the
  E-04 upload routes, which already take your own documents);
- ``me/timesheets`` — ``GET`` your time entries of a week (``from`` / ``to``, this week by
  default) with totals / ``POST`` an entry for yourself; ``me/timesheets/<id>`` — ``GET`` /
  ``PATCH`` / ``DELETE`` (drafts and rejected entries); ``me/timesheets/submit`` — ``POST`` the
  week (``from`` / ``to``) or ``ids``;
- ``me/profile`` — ``GET`` your details: names, contact, home address, language, direct deposit
  (masked, with its status), TD1 forms of the year (M-06-T05 adds the changes).

Feature keys are the sections' own (a section missing from the package answers 402 and ``me``
reports it as unavailable so the home hides its card): the root and profile
``payroll.hr_core.*``, pay stubs and slips ``payroll.core.read``, leave ``payroll.hr_leave.*``,
claims ``accounting.expense_claims.*``, time ``accounting.project_time.*``. Permissions: reads and
leave writes need ``organisation.profile.view`` (every member — the scope is the gate), claim
writes ``purchases.expenses.own``, time writes ``accounting.time.own``. Terminated employees read
pay stubs, slips and ``me`` until the end of their access period; everything else answers 403
``self_service.ended``.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, Q, QuerySet, Sum
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.catalogue.entitlements import get_resolver
from numo9.i18n.errors import api_error, define
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import pii
from .models import Worker
from .self_service import SelfServiceScope, access, access_until

MEMBER = "organisation.profile.view"  # every member: the self-service scope is the gate
HR_READ, HR_WRITE = "payroll.hr_core.read", "payroll.hr_core.write"
PAY_READ = "payroll.core.read"
LEAVE_READ, LEAVE_WRITE = "payroll.hr_leave.read", "payroll.hr_leave.write"
CLAIMS_READ, CLAIMS_WRITE = "accounting.expense_claims.read", "accounting.expense_claims.write"
TIME_READ, TIME_WRITE = "accounting.project_time.read", "accounting.project_time.write"
EXPENSES_OWN = "purchases.expenses.own"
TIME_OWN = "accounting.time.own"
REQUEST_LIMIT = 100

STUB_PDF_UNAVAILABLE = define(
    "self_service.stub_pdf_unavailable",
    _("The PDF of this pay stub isn't available yet. The figures on screen are the official ones."),
    status.HTTP_404_NOT_FOUND,
)

SLIP_PDF_UNAVAILABLE = define(
    "self_service.slip_pdf_unavailable",
    _("There's no PDF of this slip here. The boxes on screen are the ones your employer filed."),
    status.HTTP_404_NOT_FOUND,
)

# ---- seams for N-05 (stub PDF) and N-08-T18 (slip issue) -----------------------------------------

#: ``link(line, download) -> {"url", "expires_at", "name", "version"} | None`` — the signed URL
#: of the line's current, ready stub PDF; registered by N-05 (``numo9.payroll.stubs.stub_link``,
#: in ``PayrollConfig.ready``). ``None``: the line has no ready stub (yet).
StubPdf = Callable[[Any, bool], dict[str, Any] | None]
STUB_PDF: list[StubPdf] = []


def register_stub_pdf(link: StubPdf) -> None:
    """N-05 registers the pay-stub PDF source here; ``me/pay-stubs/<id>/pdf`` serves it."""
    STUB_PDF[:] = [link]


def _generated_slips(worker: Worker) -> QuerySet[Any]:
    from numo9.yearend.models import ReportType, Slip, SlipYearStatus

    return Slip.objects.filter(
        worker=worker,
        is_current=True,
        deleted_at__isnull=True,
        slip_year__status__in=[SlipYearStatus.GENERATED, SlipYearStatus.AMENDED],
    ).exclude(report_type=ReportType.CANCELLED)


#: ``slips(worker) -> QuerySet`` — the slips an employee sees; N-08-T18 (slip issue) replaces the
#: default (current slips of generated / amended years) with ``register_slip_source``: the
#: employee's current ``SlipIssue`` rows (T4, T4A and RL-1 as issued). Rows need ``public_id``,
#: ``slip_year``, ``slip_type``, ``report_type``, ``province``, ``boxes`` (and ``file_key``).
SlipSource = Callable[[Worker], QuerySet[Any]]
SLIP_SOURCE: list[SlipSource] = [_generated_slips]


def register_slip_source(source: SlipSource) -> None:
    SLIP_SOURCE[:] = [source]


#: ``link(slip, download) -> {"url", "expires_at", "name"} | None`` — the signed URL of an issued
#: slip's PDF (N-08-T18 registers ``numo9.yearend.issue.slip_link``); ``None``: no PDF (RL-1).
SlipPdf = Callable[[Any, bool], dict[str, Any] | None]
SLIP_PDF: list[SlipPdf] = []


def register_slip_pdf(link: SlipPdf) -> None:
    SLIP_PDF[:] = [link]


# ---- helpers -------------------------------------------------------------------------------------


def _money(value: Any) -> str | None:
    return None if value is None else f"{Decimal(value):.2f}"


def _available(key: str) -> bool:
    return bool(get_resolver().allows(current_org(), key))


def _today() -> dt.date:
    return timezone.localdate()


def _date(raw: Any, field: str) -> dt.date | None:
    if raw in (None, ""):
        return None
    try:
        return dt.date.fromisoformat(str(raw))
    except ValueError as error:
        raise serializers.ValidationError({field: [_("Use the YYYY-MM-DD format.")]}) from error


def person_body(worker: Worker) -> dict[str, Any]:
    return {
        "id": str(worker.public_id),
        "name": worker.display_name,
        "legal_name": worker.legal_name,
        "preferred_name": worker.preferred_name,
        "employee_number": worker.employee_number,
        "type": worker.type,
        "status": worker.status,
        "language": worker.language,
        "hire_date": worker.hire_date,
        "termination_date": worker.termination_date,
    }


# ---- pay stubs ---------------------------------------------------------------------------------


def _stub_lines(worker: Worker) -> QuerySet[Any]:
    from numo9.payroll.run_models import POSTED_STATUSES, PayRunLine

    return (
        PayRunLine.objects.filter(
            worker=worker, run__status__in=POSTED_STATUSES, run__deleted_at__isnull=True
        )
        .select_related("run")
        .order_by("-run__pay_date", "-run__id")
    )


def _issued_stubs(worker: Worker) -> dict[int, Any]:
    """The worker's issued N-05 stubs (current, ready) by pay-run line."""
    from numo9.payroll.stubs import current_stubs

    return {stub.line_id: stub for stub in current_stubs(worker)}


def stub_ref(stub: Any) -> dict[str, Any] | None:
    if stub is None:
        return None
    return {
        "id": str(stub.public_id),
        "version": stub.version,
        "reissued": stub.version > 1,
        "reason": stub.reason,
        "generated_at": stub.generated_at,
        "language": stub.language,
    }


def stub_row(line: Any, stub: Any = None) -> dict[str, Any]:
    run = line.run
    return {
        "id": str(line.public_id),
        "pay_date": run.pay_date,
        "period_start": run.period_start,
        "period_end": run.period_end,
        "run_type": run.run_type,
        "run_type_label": run.get_run_type_display(),
        "run_number": f"{run.year}-{run.sequence:02d}",
        "gross": _money(line.gross),
        "benefits": _money(line.benefits),
        "deductions": _money(line.employee_deductions),
        "net": _money(line.net),
        "hours": _money(line.hours),
        "stub": stub_ref(stub),
        "pdf_available": bool(STUB_PDF) and stub is not None,
    }


def _item_body(item: Any) -> dict[str, Any]:
    label = item.description or (item.item_type.name if item.item_type_id else "") or item.code
    return {
        "code": item.code,
        "kind": item.kind,
        "label": label,
        "quantity": _money(item.quantity),
        "rate": None if item.rate is None else f"{Decimal(item.rate):.4f}",
        "amount": _money(item.amount),
    }


def stub_detail(line: Any, stub: Any = None) -> dict[str, Any]:
    from numo9.payroll.run_models import PayItemKind, PayRunItem

    items = list(
        PayRunItem.objects.filter(line=line)
        .exclude(kind=PayItemKind.EMPLOYER)
        .select_related("item_type")
        .order_by("sort", "id")
    )
    groups: dict[str, list[dict[str, Any]]] = {
        "earnings": [],
        "benefits": [],
        "deductions": [],
        "reimbursements": [],
    }
    where = {
        PayItemKind.EARNING: "earnings",
        PayItemKind.BENEFIT: "benefits",
        PayItemKind.DEDUCTION: "deductions",
        PayItemKind.STATUTORY: "deductions",
        PayItemKind.REIMBURSEMENT: "reimbursements",
    }
    for item in items:
        groups[where[item.kind]].append(_item_body(item))
    run = line.run
    year_lines = _stub_lines(line.worker).filter(
        run__pay_date__year=run.pay_date.year, run__pay_date__lte=run.pay_date
    )
    totals = year_lines.aggregate(
        gross=Sum("gross"), net=Sum("net"), deductions=Sum("employee_deductions")
    )
    statutory = (
        PayRunItem.objects.filter(line__in=year_lines.values("pk"), kind=PayItemKind.STATUTORY)
        .values("code")
        .annotate(total=Sum("amount"))
        .order_by("code")
    )
    worker = line.worker
    row = stub_row(line, stub)
    return {
        **row,
        **groups,  # the sections replace the row's benefits / deductions amounts …
        "totals": {"benefits": row["benefits"], "deductions": row["deductions"]},  # … kept here
        "year_to_date": {
            "year": run.pay_date.year,
            "gross": _money(totals["gross"] or 0),
            "net": _money(totals["net"] or 0),
            "deductions": _money(totals["deductions"] or 0),
            "statutory": {row["code"]: _money(row["total"]) for row in statutory},
        },
        "deposit": pii.bank_masked(worker) if worker.pay_method == "direct_deposit" else "",
        "pay_method": worker.pay_method,
    }


class PayStubListView(SelfServiceScope, APIView):
    allow_terminated = True

    @requires_permission(MEMBER)
    @requires_feature(PAY_READ)
    @extend_schema(
        operation_id="me_pay_stubs_list",
        parameters=[OpenApiParameter("year", OpenApiTypes.INT)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        worker = self.self_worker(request)
        rows = _stub_lines(worker)
        years = sorted({d.year for d in rows.values_list("run__pay_date", flat=True)}, reverse=True)
        year = str(request.query_params.get("year") or "")
        if year.isdigit():
            rows = rows.filter(run__pay_date__year=int(year))
        issued = _issued_stubs(worker)
        return Response(
            {"years": years, "results": [stub_row(line, issued.get(line.pk)) for line in rows]}
        )


class PayStubDetailView(SelfServiceScope, APIView):
    allow_terminated = True

    @requires_permission(MEMBER)
    @requires_feature(PAY_READ)
    @extend_schema(operation_id="me_pay_stub_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        worker = self.self_worker(request)
        line = self.own(request, _stub_lines(worker), public_id)
        return Response(stub_detail(line, _issued_stubs(worker).get(line.pk)))


class PayStubPdfView(SelfServiceScope, APIView):
    allow_terminated = True

    @requires_permission(MEMBER)
    @requires_feature(PAY_READ)
    @extend_schema(
        operation_id="me_pay_stub_pdf",
        summary="A 5-minute signed URL of your pay stub's PDF",
        parameters=[OpenApiParameter("download", OpenApiTypes.BOOL)],
        responses={200: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        line = self.own(request, _stub_lines(self.self_worker(request)), public_id)
        download = request.query_params.get("download") in ("1", "true")
        link = STUB_PDF[0](line, download) if STUB_PDF else None
        if link is None:
            raise api_error(STUB_PDF_UNAVAILABLE)
        return Response(link)


# ---- slips ---------------------------------------------------------------------------------------


def slip_row(slip: Any) -> dict[str, Any]:
    issued = getattr(slip, "created_at", None) if hasattr(slip, "emailed_at") else None
    return {
        "id": str(slip.public_id),
        "tax_year": slip.slip_year.tax_year,
        "slip_type": slip.slip_type,
        "report_type": slip.report_type,
        "province": slip.province,
        "issued_at": issued,
        "pdf_available": bool(SLIP_PDF) and bool(getattr(slip, "file_key", "")),
    }


class SlipListView(SelfServiceScope, APIView):
    allow_terminated = True

    @requires_permission(MEMBER)
    @requires_feature(PAY_READ)
    @extend_schema(operation_id="me_slips_list", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        rows = (
            SLIP_SOURCE[0](self.self_worker(request))
            .select_related("slip_year")
            .order_by("-slip_year__tax_year", "slip_type", "id")
        )
        return Response({"results": [slip_row(s) for s in rows]})


class SlipDetailView(SelfServiceScope, APIView):
    allow_terminated = True

    @requires_permission(MEMBER)
    @requires_feature(PAY_READ)
    @extend_schema(operation_id="me_slip_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        rows = SLIP_SOURCE[0](self.self_worker(request)).select_related("slip_year")
        slip = self.own(request, rows, public_id)
        boxes = {str(k): v for k, v in sorted((slip.boxes or {}).items())}
        # the box names in the person's language (an issued slip knows them, M-06-T08)
        labels = slip.box_labels() if hasattr(slip, "box_labels") else {}
        return Response({**slip_row(slip), "boxes": boxes, "box_labels": labels})


class SlipPdfView(SelfServiceScope, APIView):
    allow_terminated = True

    @requires_permission(MEMBER)
    @requires_feature(PAY_READ)
    @extend_schema(
        operation_id="me_slip_pdf",
        summary="A 5-minute signed URL of your slip's PDF (employee copy)",
        parameters=[OpenApiParameter("download", OpenApiTypes.BOOL)],
        responses={200: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        rows = SLIP_SOURCE[0](self.self_worker(request)).select_related("slip_year")
        slip = self.own(request, rows, public_id)
        download = request.query_params.get("download") in ("1", "true")
        link = SLIP_PDF[0](slip, download) if SLIP_PDF else None
        if link is None:
            raise api_error(SLIP_PDF_UNAVAILABLE)
        return Response(link)


# ---- leave ---------------------------------------------------------------------------------------


def _own_requests(view: SelfServiceScope, request: Request) -> QuerySet[Any]:
    from numo9.leave.api import _requests

    return view.scoped(request, _requests(), "worker", owner="worker")


class LeaveInput(serializers.Serializer[Any]):
    policy = serializers.UUIDField()
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    starts_afternoon = serializers.BooleanField(default=False)
    ends_morning = serializers.BooleanField(default=False)
    hours = serializers.DecimalField(
        max_digits=6, decimal_places=2, required=False, allow_null=True, default=None
    )
    note = serializers.CharField(max_length=500, allow_blank=True, default="")
    submit = serializers.BooleanField(default=True)


class CancelInput(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=500, allow_blank=True, default="")


def _valid(serializer: type[serializers.Serializer[Any]], data: Any) -> dict[str, Any]:
    incoming = serializer(data=data)
    incoming.is_valid(raise_exception=True)
    return dict(incoming.validated_data)


def _own_policy(worker: Worker, public_id: Any) -> Any:
    from numo9.leave import accrual

    for policy in accrual.policies_for(worker, _today()):
        if str(policy.public_id) == str(public_id):
            return policy
    raise serializers.ValidationError(
        {"policy": [_("Choose one of the leave types you can request.")]}
    )


class LeaveView(SelfServiceScope, APIView):
    @requires_permission(MEMBER)
    @requires_feature(LEAVE_READ)
    @extend_schema(operation_id="me_leave", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        from numo9.leave import accrual
        from numo9.leave.api import balance_row, policy_body, request_body
        from numo9.leave.models import NO_BALANCE_TYPES

        worker, day = self.self_worker(request), _today()
        policies = accrual.policies_for(worker, day)
        balances = [
            balance_row(worker, p, day, detail=True)
            for p in policies
            if p.leave_type not in NO_BALANCE_TYPES
        ]
        rows = _own_requests(self, request).order_by("-start_date", "-id")[:REQUEST_LIMIT]
        return Response(
            {
                "as_of": day,
                "policies": [policy_body(p) for p in policies],
                "balances": balances,
                "requests": [request_body(r, request.user) for r in rows],
            }
        )


class LeaveRequestListView(SelfServiceScope, APIView):
    @requires_permission(MEMBER)
    @requires_feature(LEAVE_WRITE)
    @extend_schema(
        operation_id="me_leave_request_create",
        request=LeaveInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from numo9.leave import requests as service
        from numo9.leave.api import _guard, request_body
        from numo9.leave.models import LeaveError

        worker = self.self_worker(request)
        data = _valid(LeaveInput, request.data)
        policy = _own_policy(worker, data["policy"])
        try:
            with transaction.atomic():
                row = service.create(
                    worker,
                    policy,
                    data["start_date"],
                    data["end_date"],
                    starts_afternoon=data["starts_afternoon"],
                    ends_morning=data["ends_morning"],
                    hours=data["hours"],
                    note=data["note"],
                    user=request.user,
                )
                if data["submit"]:
                    row = service.submit(row, request.user)
        except LeaveError as error:
            raise _guard(error) from error
        return Response(request_body(row, request.user), status=status.HTTP_201_CREATED)


class LeaveRequestDetailView(SelfServiceScope, APIView):
    @requires_permission(MEMBER)
    @requires_feature(LEAVE_READ)
    @extend_schema(operation_id="me_leave_request_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.leave.api import holiday_bodies, request_body

        row = self.own(request, _own_requests(self, request), public_id)
        body = request_body(row, request.user)
        body["holidays"] = holiday_bodies(
            row.worker, row.start_date, row.end_date, row.policy.jurisdiction
        )
        return Response(body)


class LeaveRequestCancelView(SelfServiceScope, APIView):
    @requires_permission(MEMBER)
    @requires_feature(LEAVE_WRITE)
    @extend_schema(
        operation_id="me_leave_request_cancel",
        request=CancelInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.leave import requests as service
        from numo9.leave.api import _guard, request_body
        from numo9.leave.models import LeaveError

        row = self.own(request, _own_requests(self, request), public_id)
        data = _valid(CancelInput, request.data)
        try:
            row = service.cancel(row, request.user, data["reason"])
        except LeaveError as error:
            raise _guard(error) from error
        return Response(request_body(row, request.user))


class LeavePreviewView(SelfServiceScope, APIView):
    @requires_permission(MEMBER)
    @requires_feature(LEAVE_READ)
    @extend_schema(
        operation_id="me_leave_preview",
        parameters=[
            OpenApiParameter("policy", OpenApiTypes.UUID, required=True),
            OpenApiParameter("start_date", OpenApiTypes.DATE, required=True),
            OpenApiParameter("end_date", OpenApiTypes.DATE, required=True),
            OpenApiParameter("starts_afternoon", OpenApiTypes.BOOL),
            OpenApiParameter("ends_morning", OpenApiTypes.BOOL),
            OpenApiParameter("hours", OpenApiTypes.NUMBER),
            OpenApiParameter("exclude", OpenApiTypes.UUID, description="Your request being edited"),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from numo9.leave.api import preview_body, preview_params

        params = request.query_params
        worker = self.self_worker(request)
        policy = _own_policy(worker, params.get("policy"))
        start, end, hours, flags = preview_params(params)
        exclude = None
        if params.get("exclude"):
            exclude = self.own(request, _own_requests(self, request), params["exclude"])
        return Response(preview_body(worker, policy, start, end, hours, exclude, **flags))


# ---- expense claims ----------------------------------------------------------------------------


def _own_claims(view: SelfServiceScope, request: Request) -> QuerySet[Any]:
    from numo9.purchases.models import ExpenseClaim

    rows = ExpenseClaim.objects.filter(deleted_at__isnull=True).select_related(
        "claimant", "submitted_by", "decided_by", "organisation", "bill"
    )
    return view.scoped(request, rows, "claimant", owner="user")


class ClaimListView(SelfServiceScope, APIView):
    self_owner, self_field = "user", "claimant"

    @requires_permission(MEMBER)
    @requires_feature(CLAIMS_READ)
    @extend_schema(
        operation_id="me_claims_list",
        parameters=[OpenApiParameter("status", str)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from numo9.purchases.expense_api import claim_row
        from numo9.purchases.models import ExpenseClaimStatus

        rows = _own_claims(self, request)
        counts = dict(rows.values_list("status").annotate(n=Count("pk")).values_list("status", "n"))
        wanted = [s for s in str(request.query_params.get("status") or "").split(",") if s]
        if wanted:
            rows = rows.filter(status__in=wanted)
        return Response(
            {
                "counts": {key: counts.get(key, 0) for key in ExpenseClaimStatus.values},
                "results": [claim_row(c) for c in rows.order_by("-created_at", "-pk")[:200]],
            }
        )

    @requires_permission(EXPENSES_OWN)
    @requires_feature(CLAIMS_WRITE)
    @extend_schema(operation_id="me_claims_create", responses={201: OpenApiTypes.OBJECT})
    def post(self, request: Request, org: Any) -> Response:
        from numo9.purchases.expense_api import (
            ClaimSerializer,
            _resolve_lines,
            _save,
            claim_detail,
        )
        from numo9.purchases.models import ExpenseClaim

        user = self.self_link(request).user
        incoming = ClaimSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = dict(incoming.validated_data)
        values.pop("claimant", None)  # always you
        lines = _resolve_lines(values["lines"], request.user)
        with transaction.atomic():
            claim = _save(
                ExpenseClaim(organisation=current_org(), claimant=user, created_by=user),
                values,
                lines,
            )
        own = self.own(request, _own_claims(self, request), claim.public_id)
        return Response(claim_detail(own, request.user), status=status.HTTP_201_CREATED)


class ClaimDetailView(SelfServiceScope, APIView):
    self_owner, self_field = "user", "claimant"

    @requires_permission(MEMBER)
    @requires_feature(CLAIMS_READ)
    @extend_schema(operation_id="me_claim_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.purchases.expense_api import claim_detail

        claim = self.own(request, _own_claims(self, request), public_id)
        return Response(claim_detail(claim, request.user))


class ClaimSubmitView(SelfServiceScope, APIView):
    self_owner, self_field = "user", "claimant"

    @requires_permission(EXPENSES_OWN)
    @requires_feature(CLAIMS_WRITE)
    @extend_schema(
        operation_id="me_claim_submit", request=None, responses={200: OpenApiTypes.OBJECT}
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.purchases.expense_api import _refused, claim_detail
        from numo9.purchases.expense_claims import ExpenseClaimRefused, submit

        claim = self.own(request, _own_claims(self, request), public_id)
        try:
            submit(claim, request.user)
        except (ExpenseClaimRefused, DjangoValidationError) as error:
            return _refused(error)
        claim = self.own(request, _own_claims(self, request), public_id)
        return Response(claim_detail(claim, request.user))


# ---- timesheets ----------------------------------------------------------------------------------


def _week(params: Any) -> tuple[dt.date, dt.date]:
    start = _date(params.get("from"), "from")
    end = _date(params.get("to"), "to")
    if start is None:
        today = _today()
        start = today - dt.timedelta(days=today.weekday())
    if end is None or end < start:
        end = start + dt.timedelta(days=6)
    if (end - start).days > 62:
        raise serializers.ValidationError({"to": [_("Choose at most 62 days.")]})
    return start, end


def _own_entries(view: SelfServiceScope, request: Request) -> QuerySet[Any]:
    from numo9.timesheets.models import TimeEntry

    rows = TimeEntry.objects.filter(deleted_at__isnull=True)
    return view.scoped(request, rows, "user", owner="user")


class SubmitInput(serializers.Serializer[Any]):
    ids = serializers.ListField(child=serializers.UUIDField(), required=False)
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)


class TimesheetListView(SelfServiceScope, APIView):
    self_owner, self_field = "user", "user"

    @requires_permission(MEMBER)
    @requires_feature(TIME_READ)
    @extend_schema(
        operation_id="me_timesheets_list",
        parameters=[
            OpenApiParameter("from", OpenApiTypes.DATE),
            OpenApiParameter("to", OpenApiTypes.DATE),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from numo9.timesheets.api import entry_body

        start, end = _week(request.query_params)
        rows = (
            _own_entries(self, request)
            .filter(date__gte=start, date__lte=end)
            .select_related("user", "project", "task", "decided_by")
            .order_by("date", "project__code", "pk")
        )
        by_status = dict(
            rows.values_list("status").annotate(n=Count("pk")).values_list("status", "n")
        )
        minutes = rows.aggregate(total=Sum("minutes"))["total"] or 0
        days: dict[str, int] = {}
        for day, value in rows.values_list("date", "minutes"):
            days[day.isoformat()] = days.get(day.isoformat(), 0) + int(value or 0)
        return Response(
            {
                "from": start,
                "to": end,
                "minutes": int(minutes),
                "days": days,
                "counts": by_status,
                "results": [entry_body(e, request.user, False) for e in rows],
            }
        )

    @requires_permission(TIME_OWN)
    @requires_feature(TIME_WRITE)
    @extend_schema(operation_id="me_timesheets_create", responses={201: OpenApiTypes.OBJECT})
    def post(self, request: Request, org: Any) -> Response:
        from numo9.timesheets.api import EntrySerializer, _minutes, _resolve, entry_body, refused
        from numo9.timesheets.entries import create_entry

        values = _valid(EntrySerializer, request.data)
        values.pop("user", None)  # always you
        _minutes(values)
        missing = [k for k in ("project", "date") if k not in values]
        if missing:
            raise serializers.ValidationError({k: [_("This field is required.")] for k in missing})
        user = self.self_link(request).user
        try:
            made = create_entry(current_org(), user, user, _resolve(values))
        except DjangoValidationError as error:
            return refused(error)
        entry = self.own(request, _own_entries(self, request), made.public_id)
        return Response(entry_body(entry, request.user, False), status=status.HTTP_201_CREATED)


class TimesheetDetailView(SelfServiceScope, APIView):
    self_owner, self_field = "user", "user"

    @requires_permission(MEMBER)
    @requires_feature(TIME_READ)
    @extend_schema(operation_id="me_timesheet_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.timesheets.api import entry_body

        entry = self.own(request, _own_entries(self, request), public_id)
        return Response(entry_body(entry, request.user, False))

    @requires_permission(TIME_OWN)
    @requires_feature(TIME_WRITE)
    @extend_schema(operation_id="me_timesheet_update", responses={200: OpenApiTypes.OBJECT})
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.timesheets.api import EntrySerializer, _minutes, _resolve, entry_body, refused
        from numo9.timesheets.entries import update_entry

        entry = self.own(request, _own_entries(self, request), public_id)
        values = _valid(EntrySerializer, request.data)
        values.pop("user", None)
        _minutes(values)
        try:
            update_entry(entry, _resolve(values, entry))
        except DjangoValidationError as error:
            return refused(error)
        entry = self.own(request, _own_entries(self, request), public_id)
        return Response(entry_body(entry, request.user, False))

    @requires_permission(TIME_OWN)
    @requires_feature(TIME_WRITE)
    @extend_schema(operation_id="me_timesheet_delete", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.timesheets.api import refused
        from numo9.timesheets.entries import delete_entry

        entry = self.own(request, _own_entries(self, request), public_id)
        try:
            delete_entry(entry)
        except DjangoValidationError as error:
            return refused(error)
        return Response(status=status.HTTP_204_NO_CONTENT)


class TimesheetSubmitView(SelfServiceScope, APIView):
    self_owner, self_field = "user", "user"

    @requires_permission(TIME_OWN)
    @requires_feature(TIME_WRITE)
    @extend_schema(
        operation_id="me_timesheets_submit",
        request=SubmitInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from numo9.timesheets.api import outcome_body
        from numo9.timesheets.workflow import submit

        values = _valid(SubmitInput, request.data)
        rows = _own_entries(self, request)
        if values.get("ids"):
            ids = [str(i) for i in values["ids"]]
            entries = list(rows.filter(public_id__in=ids))
            if len(entries) != len(set(ids)):
                raise api_error_not_found()
        else:
            start, end = values.get("date_from"), values.get("date_to")
            if start is None or end is None:
                raise serializers.ValidationError({"ids": [_("Choose the entries, or a week.")]})
            entries = list(rows.filter(date__gte=start, date__lte=end))
        return outcome_body(submit(current_org(), entries, request.user), request, "submitted")


def api_error_not_found() -> Exception:
    from .self_service import NOT_FOUND

    return api_error(NOT_FOUND)


# ---- profile -------------------------------------------------------------------------------------


def change_body(row: Any) -> dict[str, Any]:
    """A profile change request — never a bank number (the masked account only)."""
    return {
        "id": str(row.public_id),
        "kind": row.kind,
        "status": row.status,
        "values": row.payload,
        "effective_from": row.effective_from,
        "requested_at": row.created_at,
        "decided_at": row.reviewed_at,
        "decided_by": (row.reviewed_by.name or row.reviewed_by.email) if row.reviewed_by else None,
        "rejection_reason": row.rejection_reason,
    }


def recent_changes(worker: Worker) -> list[Any]:
    from .selfservice_models import ProfileChangeRequest

    return list(
        ProfileChangeRequest.objects.filter(worker=worker, deleted_at__isnull=True)
        .select_related("reviewed_by")
        .order_by("-created_at", "-id")[:20]
    )


def profile_body(worker: Worker) -> dict[str, Any]:
    from numo9.people import direct_deposit, profile_changes, td1, worker_users

    settings = worker_users.settings_for(worker.organisation)
    year = _today().year
    forms = [
        {
            "id": str(c.public_id),
            "jurisdiction": c.jurisdiction,
            "tax_year": c.tax_year,
            "total_claim_amount": _money(c.total_claim_amount),
            "claim_code": c.claim_code,
            "effective_from": c.effective_from,
            "source": c.source,
        }
        for c in td1.claims_of(worker, year)
    ]
    pending = direct_deposit.pending_of(worker)
    return {
        **person_body(worker),
        "legal_first_name": worker.legal_first_name,
        "legal_last_name": worker.legal_last_name,
        "email": worker.email,
        "phone": worker.phone,
        "address": {
            "line1": worker.address_line1,
            "line2": worker.address_line2,
            "city": worker.city,
            "province": worker.province,
            "postal_code": worker.postal_code,
        },
        "emergency_contact": {
            "name": worker.emergency_contact_name,
            "relationship": worker.emergency_contact_relationship,
            "phone": worker.emergency_contact_phone,
        },
        "province_of_employment": worker.province_of_employment,
        "sin": pii.sin_masked(worker),
        "pay_method": worker.pay_method,
        "direct_deposit": {
            "account": pii.bank_masked(worker),
            "status": direct_deposit.status(worker),
            "pending": direct_deposit.masked(pending) if pending is not None else None,
        },
        "td1": {"tax_year": year, "forms": forms},
        "approvals": {
            "bank": settings.approve_bank_changes,
            "td1": settings.approve_td1_changes,
        },
        "next_effective": profile_changes.effective_day(worker),
        "changes": [change_body(c) for c in recent_changes(worker)],
    }


class ProfileInput(serializers.Serializer[Any]):
    preferred_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    language = serializers.ChoiceField(choices=["en-ca", "fr-ca"], required=False)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    address_line1 = serializers.CharField(max_length=200, required=False, allow_blank=True)
    address_line2 = serializers.CharField(max_length=200, required=False, allow_blank=True)
    city = serializers.CharField(max_length=100, required=False, allow_blank=True)
    province = serializers.CharField(max_length=2, required=False, allow_blank=True)
    postal_code = serializers.CharField(max_length=7, required=False, allow_blank=True)
    emergency_contact_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    emergency_contact_relationship = serializers.CharField(
        max_length=60, required=False, allow_blank=True
    )
    emergency_contact_phone = serializers.CharField(max_length=20, required=False, allow_blank=True)


class ChangeInput(serializers.Serializer[Any]):
    kind = serializers.ChoiceField(choices=["bank", "td1"])
    institution = serializers.CharField(max_length=3, required=False, allow_blank=True)
    transit = serializers.CharField(max_length=5, required=False, allow_blank=True)
    account = serializers.CharField(max_length=12, required=False, allow_blank=True)
    document = serializers.UUIDField(required=False, allow_null=True)
    jurisdiction = serializers.CharField(max_length=3, required=False)
    tax_year = serializers.IntegerField(min_value=2000, max_value=2100, required=False)
    total_claim_amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)
    additional_tax = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)
    multiple_employers = serializers.BooleanField(required=False)
    non_resident = serializers.BooleanField(required=False)
    exempt = serializers.BooleanField(required=False)


def _own_document(user: Any, public_id: Any) -> Any:
    from numo9.files.models import Document

    found = Document.objects.filter(
        public_id=public_id, deleted_at__isnull=True, created_by=user
    ).first()
    if found is None:
        raise serializers.ValidationError({"document": [_("Upload the document first.")]})
    return found


class ProfileView(SelfServiceScope, APIView):
    @requires_permission(MEMBER)
    @requires_feature(HR_READ)
    @extend_schema(operation_id="me_profile_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        return Response(profile_body(self.self_worker(request)))

    @requires_permission(MEMBER)
    @requires_feature(HR_WRITE)
    @extend_schema(
        operation_id="me_profile_update", request=ProfileInput, responses={200: OpenApiTypes.OBJECT}
    )
    def patch(self, request: Request, org: Any) -> Response:
        """Address, telephone, emergency contact, preferred name and language: saved at once."""
        from numo9.contacts.api import drf_errors

        from . import profile_changes

        data = _valid(ProfileInput, request.data)
        try:
            worker = profile_changes.update_profile(self.self_worker(request), data, request.user)
        except DjangoValidationError as error:
            raise drf_errors(error) from error
        return Response(profile_body(worker))


class ProfileChangeListView(SelfServiceScope, APIView):
    @requires_permission(MEMBER)
    @requires_feature(HR_READ)
    @extend_schema(operation_id="me_profile_changes", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        return Response(
            {"results": [change_body(c) for c in recent_changes(self.self_worker(request))]}
        )

    @requires_permission(MEMBER)
    @requires_feature(HR_WRITE)
    @extend_schema(
        operation_id="me_profile_change_create",
        request=ChangeInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        """A direct-deposit or TD1 change: waits for HR, or applies at once (organisation's
        setting); effective from the next unprocessed pay run."""
        from numo9.contacts.api import drf_errors

        from . import profile_changes

        data = _valid(ChangeInput, request.data)
        worker = self.self_worker(request)
        try:
            if data["kind"] == "bank":
                document = (
                    _own_document(request.user, data["document"]) if data.get("document") else None
                )
                row = profile_changes.request_bank(
                    worker,
                    request.user,
                    data.get("institution", ""),
                    data.get("transit", ""),
                    data.get("account", ""),
                    document=document,
                )
            else:
                missing = [
                    k for k in ("jurisdiction", "tax_year", "total_claim_amount") if k not in data
                ]
                if missing:
                    raise serializers.ValidationError(
                        {k: [_("This field is required.")] for k in missing}
                    )
                extra = {k: data[k] for k in profile_changes.TD1_FIELDS if k in data}
                row = profile_changes.request_td1(
                    worker,
                    request.user,
                    data["jurisdiction"],
                    data["tax_year"],
                    data["total_claim_amount"],
                    **extra,
                )
        except DjangoValidationError as error:
            raise drf_errors(error) from error
        return Response(change_body(row), status=status.HTTP_201_CREATED)


class UploadInput(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=255)
    size = serializers.IntegerField(min_value=0)


class UploadView(SelfServiceScope, APIView):
    """Start an upload of your own document (void cheque, signed TD1): A-06 presigned flow."""

    @requires_permission(MEMBER)
    @requires_feature(HR_WRITE)
    @extend_schema(
        operation_id="me_upload_start", request=UploadInput, responses={201: OpenApiTypes.OBJECT}
    )
    def post(self, request: Request, org: Any) -> Response:
        from numo9.files import services
        from numo9.files.api import storage_errors
        from numo9.files.models import MAX_FILE_SIZE
        from numo9.files.serializers import DocumentSerializer

        self.self_worker(request)
        data = _valid(UploadInput, request.data)
        with storage_errors():
            document, form = services.create_upload(data["name"], data["size"], user=request.user)
        return Response(
            {
                "document": DocumentSerializer(document).data,
                "upload": {"url": form["url"], "fields": form["fields"]},
                "max_size": MAX_FILE_SIZE,
            },
            status=status.HTTP_201_CREATED,
        )


class UploadFinalizeView(SelfServiceScope, APIView):
    self_owner, self_field = "user", "created_by"

    @requires_permission(MEMBER)
    @requires_feature(HR_WRITE)
    @extend_schema(
        operation_id="me_upload_finalize", request=None, responses={200: OpenApiTypes.OBJECT}
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.files import services, storage
        from numo9.files.api import storage_errors
        from numo9.files.models import Document
        from numo9.files.serializers import DocumentSerializer

        document = self.own(request, Document.objects.filter(deleted_at__isnull=True), public_id)
        with storage_errors():
            try:
                shown = services.finalize_upload(document)
            except storage.ForeignDocument as exc:
                raise api_error_not_found() from exc
        return Response(dict(DocumentSerializer(shown).data))


# ---- the root: who you are here and the home cards -------------------------------------------


def next_pay(worker: Worker, today: dt.date | None = None) -> dict[str, Any] | None:
    """The worker's next scheduled pay date (Y-03-T04): the first period of the pay schedule of
    their pay setup in force today (N-02 ``periods.upcoming``: weekends and statutory holidays
    moved) whose pay date is on or after today and after the schedule's last posted regular run.
    ``None`` without a pay setup or with an inactive / archived schedule."""
    from numo9.payroll import periods
    from numo9.payroll.population import pay_on
    from numo9.payroll.run_models import POSTED_STATUSES, PayRun, PayRunType

    day = today or _today()
    pay = pay_on(worker, None, day)
    schedule = pay.schedule if pay is not None else None
    if schedule is None or not schedule.active or schedule.deleted_at is not None:
        return None
    last_paid = (
        PayRun.objects.filter(
            schedule=schedule,
            run_type=PayRunType.REGULAR,
            status__in=POSTED_STATUSES,
            deleted_at__isnull=True,
        )
        .order_by("-pay_date")
        .values_list("pay_date", flat=True)
        .first()
    )
    for period in periods.upcoming(schedule, day, 3):
        if last_paid is None or period.pay_date > last_paid:
            return {
                "pay_date": period.pay_date,
                "period_start": period.start,
                "period_end": period.end,
                "schedule": schedule.name,
                "frequency": schedule.frequency,
            }
    return None


def _cards(
    view: SelfServiceScope, request: Request, worker: Worker, sections: dict[str, bool]
) -> dict[str, Any]:
    cards: dict[str, Any] = {}
    if sections["pay"]:
        latest = _stub_lines(worker).first()
        cards["latest_pay"] = (
            stub_row(latest, _issued_stubs(worker).get(latest.pk)) if latest is not None else None
        )
        cards["next_pay"] = next_pay(worker) if access(worker) == "full" else None
    if sections["leave"] and access(worker) == "full":
        from numo9.leave import accrual, ledger, requests
        from numo9.leave.api import _num
        from numo9.leave.models import LeaveType

        vacation = None
        for policy in accrual.policies_for(worker, _today(), LeaveType.VACATION):
            held = ledger.balance(worker, policy)
            pending = requests.pending_days(worker, policy)
            vacation = {
                "policy": {"id": str(policy.public_id), "name": policy.name},
                "days": _num(held.days),
                "pending": _num(pending),
                "available": _num(held.days - pending),
            }
            break
        cards["vacation"] = vacation
    documents: dict[str, Any] = {}
    if sections["pay"]:
        slips = SLIP_SOURCE[0](worker).select_related("slip_year")
        latest_year = (
            slips.order_by("-slip_year__tax_year")
            .values_list("slip_year__tax_year", flat=True)
            .first()
        )
        documents["slips"] = slips.count()
        documents["latest_slip_year"] = latest_year
    if sections["documents"]:
        from numo9.hrdocs.models import Acknowledgement, AcknowledgementStatus

        documents["to_acknowledge"] = Acknowledgement.objects.filter(
            worker=worker, status=AcknowledgementStatus.PENDING, deleted_at__isnull=True
        ).count()
    cards["documents"] = documents
    if sections["claims"] and access(worker) == "full":
        counts = dict(
            _own_claims(view, request)
            .values_list("status")
            .annotate(n=Count("pk"))
            .values_list("status", "n")
        )
        cards["claims"] = {"draft": counts.get("draft", 0), "submitted": counts.get("submitted", 0)}
    if sections["timesheets"] and access(worker) == "full":
        start, end = _week({})
        rows = _own_entries(view, request).filter(date__gte=start, date__lte=end)
        cards["timesheet"] = {
            "from": start,
            "to": end,
            "minutes": int(rows.aggregate(total=Sum("minutes"))["total"] or 0),
            "drafts": rows.filter(Q(status="draft") | Q(status="rejected")).count(),
        }
    return cards


class MeView(SelfServiceScope, APIView):
    allow_terminated = True

    @requires_permission(MEMBER)
    @requires_feature(HR_READ)
    @extend_schema(operation_id="me_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        link = self.self_link(request)
        worker: Worker = link.worker
        level = access(worker)
        sections = {
            "pay": _available(PAY_READ),
            "leave": _available(LEAVE_READ),
            "claims": _available(CLAIMS_READ),
            "timesheets": _available(TIME_READ),
            "documents": _available("payroll.hr_documents.read"),
            "profile": True,
        }
        if level != "full":  # terminated: stubs and slips only
            sections.update(leave=False, claims=False, timesheets=False, profile=False)
        organisation = worker.organisation
        return Response(
            {
                "organisation": {"id": str(organisation.public_id), "name": organisation.name},
                "worker": person_body(worker),
                "access": level,
                "access_until": access_until(worker),
                "tour_completed": link.tour_completed_at is not None,
                "sections": sections,
                "cards": _cards(self, request, worker, sections),
            }
        )


__all__ = ["register_slip_pdf", "register_slip_source", "register_stub_pdf"]
