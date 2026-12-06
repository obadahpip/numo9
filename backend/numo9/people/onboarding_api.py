"""Onboarding / offboarding API (M-04-T10), under ``/api/v1/o/<org>/people/``.

Checklists (M-04-T02 / T03):

- ``checklists?worker=&kind=&status=`` — the workers' checklists (latest anchor first) with their
  progress;
- ``checklists/<id>`` — one checklist: items (title in the person's language, owner role, due
  date, status in words, overdue, note, who completed it and when, required, the accessible row
  name), progress (done / skipped / total / required open / percent and its sentence) and
  ``my_roles`` — the owner roles of the signed-in person (the "Mine" filter);
- ``checklists/<id>/items/<code>`` — ``POST {action: complete | skip | reopen, note}`` (a skip
  needs a note; required tasks can't be skipped).

TD1 (M-04-T04 … T06):

- ``td1?worker=&tax_year=`` — the year's forms on file, the forms needed (federal and the
  province of employment's — TP-1015.3 in Québec), which are missing (the "TD1 missing" warning),
  and the helper: per form its lines with guidance, the basic personal amount of the payroll
  edition in force (or none yet), the flags' help;
- ``td1`` — ``POST {worker, jurisdiction, tax_year, total_claim_amount, lines, effective_from,
  additional_tax, multiple_employers, non_resident, exempt, prescribed_zone, signed_on}`` captures
  a form (source HR; the same start date updates it); the claim code follows from the edition;
- ``td1/preview`` — ``POST {jurisdiction, tax_year, total_claim_amount, exempt, effective_from}``
  → the claim code and TC of the edition in force (no edition yet → ``code`` empty and the
  reason) — the helper's live code;
- ``td1/<id>`` — ``GET`` one form; ``td1/<id>/signed-forms`` — ``GET`` / ``POST {document}`` the
  signed copies (A-06).

Direct deposit (M-04-T07):

- ``direct-deposit?worker=`` — the status (none / pending / verified / unverified), the worker's
  masked account and the submissions (masked ``•••• 4521``, source, status, who, when, rejection
  reason, documents) — never a bank number;
- ``direct-deposit`` — ``POST {worker, institution, transit, account, document}`` (entered by HR);
- ``direct-deposit/<id>/documents`` — ``POST {document}``; ``direct-deposit/<id>/verify`` —
  ``POST`` (someone other than the submitter, with a document); ``direct-deposit/<id>/reject`` —
  ``POST {reason}``.

Offboarding (M-04-T09 wizard, ``numo9.people.offboarding``):

- ``offboarding?worker=`` — the termination (last day, reason), the offboarding checklists with
  their progress and the final-pay tasks (``final_pay``, ``vacation_payout``, ``roe``) and their
  state (``complete`` when every required task is done), the ROE reason codes for step 1, the
  final run and the open ROE when they exist, the end of self-service; ``wizard_available``;
- ``offboarding/preview?worker=&last_day=`` — the final-pay step: schedule, pay date, the regular
  run covering the last day, the vacation bank, timesheet hours after the last day;
- ``offboarding`` — ``POST {worker, last_day, reason_code, note, pay_date, severance,
  pay_in_lieu, access_revoked, equipment_returned, create_roe}`` completes the wizard (201 with
  the state and ``result``: the run, the ROE, what was skipped and why, the tasks ticked).

Feature keys ``payroll.hr_core.read`` / ``.write`` (the plan's "hr.core"); permissions
``hr.worker.view`` / ``.edit``. Another organisation's worker, checklist, form or submission is a
404. Validation refusals keep the services' field names.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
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
from numo9.payroll.jurisdictions import FEDERAL, Jurisdiction
from numo9.rbac.drf import requires_permission

from . import checklists, direct_deposit, offboarding, pii, td1
from .checklist_copy import item_label, localise, progress_text
from .checklist_models import ChecklistKind, ItemStatus, WorkerChecklist, WorkerChecklistItem
from .models import DirectDepositSubmission, Worker
from .permissions import WORKER_EDIT, WORKER_VIEW
from .reveal_api import live_worker
from .td1_lines import flags_help, lines_for
from .td1_models import TD1Claim, form_name

READ = "payroll.hr_core.read"
WRITE = "payroll.hr_core.write"
FINAL_PAY_TASKS = ("final_pay", "vacation_payout", "roe")
#: Owner roles of a checklist task each organisation role looks after ("Mine").
ROLE_OWNERS: dict[str, tuple[str, ...]] = {
    "owner": ("hr", "payroll", "manager", "it"),
    "admin": ("hr", "payroll", "manager", "it"),
    "accountant_delegate": ("payroll",),
    "payroll": ("payroll",),
    "hr": ("hr",),
    "employee": ("employee",),
}


def _today() -> dt.date:
    return timezone.localdate()


def _service(call: Any, *args: Any, **kwargs: Any) -> Any:
    try:
        return call(*args, **kwargs)
    except DjangoValidationError as error:
        raise drf_errors(error) from error


def _one(model: Any, public_id: Any) -> Any:
    try:
        found = model.objects.filter(public_id=public_id, deleted_at__isnull=True).first()
    except DjangoValidationError:
        found = None
    if found is None:
        raise NotFound
    return found


def _worker_param(request: Request) -> Worker:
    raw = request.query_params.get("worker")
    if not raw:
        raise drf_errors(
            DjangoValidationError(
                {"worker": DjangoValidationError(_("Choose a worker."), code="required")}
            )
        )
    return live_worker(raw)


def _valid(serializer: type[serializers.Serializer[Any]], data: Any) -> dict[str, Any]:
    incoming = serializer(data=data)
    incoming.is_valid(raise_exception=True)
    return dict(incoming.validated_data)


def _who(user: Any) -> dict[str, str] | None:
    if user is None:
        return None
    return {"id": str(getattr(user, "public_id", user.pk)), "name": user.name or user.email}


def _money(value: Any) -> str:
    return format(Decimal(value).quantize(Decimal("0.01")), "f")


def _documents(rows: list[Any]) -> list[dict[str, Any]]:
    return [
        {"id": str(d.public_id), "name": d.name, "status": d.status, "size": d.size} for d in rows
    ]


def my_roles(request: Request) -> list[str]:
    from numo9.tenancy.context import current_org
    from numo9.tenancy.models import OrganisationMember

    user_id = getattr(request.user, "pk", None)
    if user_id is None:
        return []
    member = OrganisationMember.objects.filter(organisation=current_org(), user_id=user_id).first()
    return list(ROLE_OWNERS.get(getattr(member, "role", ""), ()))


# ---- checklists ----------------------------------------------------------------------------------


def progress_body(checklist: WorkerChecklist) -> dict[str, Any]:
    done = checklists.progress(checklist)
    return {
        "done": done.done,
        "skipped": done.skipped,
        "total": done.total,
        "required_open": done.required_open,
        "percent": done.percent,
        "text": progress_text(done.done, done.total),
    }


def checklist_summary(row: WorkerChecklist) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        "worker": {"id": str(row.worker.public_id), "name": row.worker.display_name},
        "kind": row.kind,
        "name": localise(row.name),
        "anchor_date": row.anchor_date,
        "status": row.status,
        "completed_at": row.completed_at,
        "progress": progress_body(row),
    }


def item_body(item: WorkerChecklistItem, today: dt.date) -> dict[str, Any]:
    late = item.status == ItemStatus.OPEN and item.due_date < today
    return {
        "code": item.code,
        "position": item.position,
        "title": localise(item.title),
        "description": localise(item.description),
        "owner_role": item.owner_role,
        "owner_label": str(item.get_owner_role_display()),
        "due_date": item.due_date,
        "status": item.status,
        "status_label": str(item.get_status_display()),
        "overdue": late,
        "overdue_days": (today - item.due_date).days if late else 0,
        "required": item.required,
        "note": item.note,
        "completed_by": _who(item.completed_by),
        "completed_at": item.completed_at,
        "label": item_label(item),
    }


def checklist_detail(row: WorkerChecklist, request: Request) -> dict[str, Any]:
    today = _today()
    return {
        **checklist_summary(row),
        "template": localise(row.template.name) if row.template is not None else "",
        "items": [item_body(i, today) for i in checklists.items(row)],
        "my_roles": my_roles(request),
        "today": today,
    }


class ItemActionInput(serializers.Serializer[Any]):
    action = serializers.ChoiceField(choices=("complete", "skip", "reopen"))
    note = serializers.CharField(max_length=1000, allow_blank=True, required=False, default="")


class ChecklistListView(APIView):
    queryset = WorkerChecklist._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="people_checklists_list",
        parameters=[
            OpenApiParameter("worker", OpenApiTypes.UUID),
            OpenApiParameter("kind", OpenApiTypes.STR),
            OpenApiParameter("status", OpenApiTypes.STR),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = WorkerChecklist.objects.filter(deleted_at__isnull=True).select_related("worker")
        if request.query_params.get("worker"):
            rows = rows.filter(worker=live_worker(request.query_params["worker"]))
        if (kind := request.query_params.get("kind")) in ChecklistKind.values:
            rows = rows.filter(kind=kind)
        if wanted := request.query_params.get("status"):
            rows = rows.filter(status=wanted)
        return Response(
            {"results": [checklist_summary(r) for r in rows.order_by("-anchor_date", "-id")]}
        )


class ChecklistDetailView(APIView):
    queryset = WorkerChecklist._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="people_checklist_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(checklist_detail(_one(WorkerChecklist, public_id), request))


class ChecklistItemView(APIView):
    queryset = WorkerChecklist._base_manager.none()

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_checklist_item_action",
        request=ItemActionInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any, code: str) -> Response:
        row = _one(WorkerChecklist, public_id)
        try:
            item = checklists.item_by_code(row, code)
        except WorkerChecklistItem.DoesNotExist:
            raise NotFound from None
        data = _valid(ItemActionInput, request.data)
        if data["action"] == "complete":
            _service(checklists.complete_item, item, request.user, data["note"])
        elif data["action"] == "skip":
            _service(checklists.skip_item, item, request.user, data["note"])
        else:
            _service(checklists.reopen_item, item, request.user)
        row.refresh_from_db()
        return Response(checklist_detail(row, request))


# ---- TD1 -----------------------------------------------------------------------------------------


def claim_body(claim: TD1Claim) -> dict[str, Any]:
    return {
        "id": str(claim.public_id),
        "worker": str(claim.worker.public_id),
        "jurisdiction": claim.jurisdiction,
        "form_name": claim.form_name,
        "tax_year": claim.tax_year,
        "effective_from": claim.effective_from,
        "total_claim_amount": _money(claim.total_claim_amount),
        "lines": claim.lines or {},
        "claim_code": claim.claim_code,
        "claim_code_edition": (
            claim.claim_code_edition.name if claim.claim_code_edition is not None else ""
        ),
        "additional_tax": _money(claim.additional_tax),
        "multiple_employers": claim.multiple_employers,
        "non_resident": claim.non_resident,
        "exempt": claim.exempt,
        "prescribed_zone": claim.prescribed_zone,
        "source": claim.source,
        "signed_on": claim.signed_on,
        "signed_forms": _documents(td1.signed_forms(claim)),
        "updated_at": claim.updated_at,
    }


def _edition_amounts(province: str, day: dt.date) -> dict[str, Any]:
    """The basic personal amounts of the edition in force on ``day`` (none before it's loaded)."""
    from numo9.payroll.constants import constants_for

    try:
        constants = constants_for(day, province)
    except Exception:  # noqa: BLE001 - no edition of the year (PayrollError) or incomplete tables
        return {"edition": None, FEDERAL: None, province: None}
    return {
        "edition": constants.edition_name,
        FEDERAL: _money(constants.bpaf_max),
        province: _money(constants.provincial_bpa),
    }


class CaptureInput(serializers.Serializer[Any]):
    worker = serializers.UUIDField()
    jurisdiction = serializers.ChoiceField(choices=Jurisdiction.choices)
    tax_year = serializers.IntegerField(min_value=2000, max_value=2100)
    total_claim_amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    lines = serializers.DictField(child=serializers.CharField(), required=False, default=dict)
    effective_from = serializers.DateField(required=False, allow_null=True, default=None)
    additional_tax = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, default=Decimal("0")
    )
    multiple_employers = serializers.BooleanField(required=False, default=False)
    non_resident = serializers.BooleanField(required=False, default=False)
    exempt = serializers.BooleanField(required=False, default=False)
    prescribed_zone = serializers.BooleanField(required=False, default=False)
    signed_on = serializers.DateField(required=False, allow_null=True, default=None)


class PreviewInput(serializers.Serializer[Any]):
    jurisdiction = serializers.ChoiceField(choices=Jurisdiction.choices)
    tax_year = serializers.IntegerField(min_value=2000, max_value=2100)
    total_claim_amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    exempt = serializers.BooleanField(required=False, default=False)
    effective_from = serializers.DateField(required=False, allow_null=True, default=None)


class DocumentInput(serializers.Serializer[Any]):
    document = serializers.UUIDField()


class TD1ListView(APIView):
    queryset = TD1Claim._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="people_td1_list",
        parameters=[
            OpenApiParameter("worker", OpenApiTypes.UUID, required=True),
            OpenApiParameter("tax_year", OpenApiTypes.INT),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        worker = _worker_param(request)
        today = _today()
        try:
            year = int(request.query_params.get("tax_year") or today.year)
        except ValueError:
            year = today.year
        day = today if today.year == year else dt.date(year, 1, 1)
        province = td1.province_for_pay(worker, day)
        needed = [FEDERAL, province]
        claims = td1.claims_of(worker, year)
        missing = td1.forms_missing(worker, day)
        amounts = _edition_amounts(province, day)
        return Response(
            {
                "worker": {"id": str(worker.public_id), "name": worker.display_name},
                "tax_year": year,
                "province": province,
                "forms": [
                    {
                        "jurisdiction": code,
                        "form_name": form_name(code),
                        "lines": lines_for(code),
                        "basic_personal_amount": amounts.get(code),
                        "on_file": any(c.jurisdiction == code for c in claims),
                    }
                    for code in needed
                ],
                "edition": amounts["edition"],
                "claims": [claim_body(c) for c in claims],
                "missing": list(missing),
                "missing_message": td1.missing_message(worker, year, missing) if missing else "",
                "flags_help": flags_help(),
            }
        )

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_td1_capture",
        request=CaptureInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _valid(CaptureInput, request.data)
        worker = live_worker(data.pop("worker"))
        jurisdiction = data.pop("jurisdiction")
        year = data.pop("tax_year")
        total = data.pop("total_claim_amount")
        if not data.get("effective_from"):
            data.pop("effective_from", None)
        claim = _service(
            td1.capture, worker, jurisdiction, year, total, user=request.user, source="hr", **data
        )
        return Response(claim_body(claim), status=status.HTTP_201_CREATED)


class TD1PreviewView(APIView):
    queryset = TD1Claim._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="people_td1_preview",
        request=PreviewInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _valid(PreviewInput, request.data)
        day = data.get("effective_from") or dt.date(data["tax_year"], 1, 1)
        try:
            found = td1.resolve(
                data["total_claim_amount"], data["jurisdiction"], day, exempt=data["exempt"]
            )
        except DjangoValidationError as error:
            return Response(
                {
                    "code": "",
                    "tc": None,
                    "from_table": False,
                    "edition": None,
                    "reason": " ".join(str(m) for m in error.messages),
                }
            )
        return Response(
            {
                "code": found.code,
                "tc": _money(found.tc),
                "from_table": found.from_table,
                "edition": found.edition_name,
                "reason": "",
            }
        )


class TD1DetailView(APIView):
    queryset = TD1Claim._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="people_td1_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(claim_body(_one(TD1Claim, public_id)))


class TD1SignedFormsView(APIView):
    queryset = TD1Claim._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="people_td1_signed_forms", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        claim = _one(TD1Claim, public_id)
        return Response({"results": _documents(td1.signed_forms(claim))})

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_td1_signed_form_attach",
        request=DocumentInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.files.api import get_document

        claim = _one(TD1Claim, public_id)
        document = get_document(_valid(DocumentInput, request.data)["document"])
        _service(td1.attach_signed_form, claim, document, user=request.user)
        return Response(claim_body(claim), status=status.HTTP_201_CREATED)


# ---- direct deposit ------------------------------------------------------------------------------


def submission_body(row: DirectDepositSubmission) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        "masked": direct_deposit.masked(row),
        "source": row.source,
        "status": row.status,
        "status_label": str(row.get_status_display()),
        "submitted_by": _who(row.submitted_by),
        "submitted_at": row.created_at,
        "reviewed_by": _who(row.reviewed_by),
        "reviewed_at": row.reviewed_at,
        "rejection_reason": row.rejection_reason,
        "documents": _documents(direct_deposit.documents(row)),
    }


class BankInput(serializers.Serializer[Any]):
    worker = serializers.UUIDField()
    institution = serializers.CharField(max_length=10)
    transit = serializers.CharField(max_length=10)
    account = serializers.CharField(max_length=20)
    document = serializers.UUIDField(required=False, allow_null=True, default=None)


class RejectInput(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=300, allow_blank=True)


class DirectDepositListView(APIView):
    queryset = DirectDepositSubmission._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="people_direct_deposit_list",
        parameters=[OpenApiParameter("worker", OpenApiTypes.UUID, required=True)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        worker = _worker_param(request)
        rows = DirectDepositSubmission.objects.filter(
            worker=worker, deleted_at__isnull=True
        ).select_related("submitted_by", "reviewed_by")
        return Response(
            {
                "worker": {"id": str(worker.public_id), "name": worker.display_name},
                "status": direct_deposit.status(worker),
                "pay_method": worker.pay_method,
                "account": pii.bank_masked(worker) if pii.has_bank(worker) else "",
                "submissions": [submission_body(r) for r in rows.order_by("-created_at", "-id")],
            }
        )

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_direct_deposit_submit",
        request=BankInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from numo9.files.api import get_document

        data = _valid(BankInput, request.data)
        worker = live_worker(data["worker"])
        document = get_document(data["document"]) if data.get("document") else None
        row = _service(
            direct_deposit.submit,
            worker,
            data["institution"],
            data["transit"],
            data["account"],
            request.user,
            source="hr",
            document=document,
        )
        return Response(submission_body(row), status=status.HTTP_201_CREATED)


class DirectDepositDocumentView(APIView):
    queryset = DirectDepositSubmission._base_manager.none()

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_direct_deposit_document",
        request=DocumentInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.files.api import get_document

        row = _one(DirectDepositSubmission, public_id)
        document = get_document(_valid(DocumentInput, request.data)["document"])
        _service(direct_deposit.attach_document, row, document, request.user)
        return Response(submission_body(row), status=status.HTTP_201_CREATED)


class DirectDepositVerifyView(APIView):
    queryset = DirectDepositSubmission._base_manager.none()

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_direct_deposit_verify", responses={200: OpenApiTypes.OBJECT}
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _service(
            direct_deposit.verify, _one(DirectDepositSubmission, public_id), request.user
        )
        return Response(submission_body(row))


class DirectDepositRejectView(APIView):
    queryset = DirectDepositSubmission._base_manager.none()

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_direct_deposit_reject",
        request=RejectInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        found = _one(DirectDepositSubmission, public_id)
        data = _valid(RejectInput, request.data)
        row = _service(
            direct_deposit.reject,
            found,
            request.user,
            data["reason"],
        )
        return Response(submission_body(row))


# ---- offboarding ---------------------------------------------------------------------------------


class OffboardingInput(serializers.Serializer[Any]):
    worker = serializers.UUIDField()
    last_day = serializers.DateField()
    reason_code = serializers.CharField(max_length=3)
    note = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    pay_date = serializers.DateField(required=False, allow_null=True, default=None)
    severance = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, default=Decimal("0")
    )
    pay_in_lieu = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, default=Decimal("0")
    )
    access_revoked = serializers.BooleanField(required=False, default=False)
    equipment_returned = serializers.BooleanField(required=False, default=False)
    create_roe = serializers.BooleanField(required=False, default=True)


def _offboarding_checklists(worker: Worker, today: dt.date) -> list[dict[str, Any]]:
    rows = WorkerChecklist.objects.filter(
        worker=worker, kind=ChecklistKind.OFFBOARDING, deleted_at__isnull=True
    ).order_by("-anchor_date", "-id")
    found = []
    for row in rows:
        items = {i.code: i for i in checklists.items(row)}
        found.append(
            {
                **checklist_summary(row),
                "final_pay_tasks": [
                    item_body(items[code], today) for code in FINAL_PAY_TASKS if code in items
                ],
                "complete": checklists.progress(row).required_open == 0,
            }
        )
    return found


def offboarding_body(worker: Worker) -> dict[str, Any]:
    from .models import EmploymentPeriod

    period = (
        EmploymentPeriod.objects.filter(worker=worker, end_date__isnull=False)
        .order_by("-end_date")
        .first()
    )
    return {
        "worker": {
            "id": str(worker.public_id),
            "name": worker.display_name,
            "status": worker.status,
            "type": worker.type,
            "hire_date": worker.hire_date,
        },
        "last_day": worker.termination_date,
        "reason": getattr(period, "termination_reason", "") or "",
        "checklists": _offboarding_checklists(worker, _today()),
        # M-04-T09: the wizard (draft workers were never hired: nothing to offboard).
        "wizard_available": worker.status != "draft",
        "reasons": offboarding.reasons(),
        "final_run": offboarding.run_ref(offboarding.final_runs(worker).first()),
        "roe": offboarding.roe_ref(offboarding.open_roe(worker)),
        "self_service_ends_on": offboarding.self_service_ends_on(worker),
        "self_service_days": offboarding.SELF_SERVICE_DAYS,
    }


class OffboardingView(APIView):
    queryset = WorkerChecklist._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="people_offboarding",
        parameters=[OpenApiParameter("worker", OpenApiTypes.UUID, required=True)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(offboarding_body(_worker_param(request)))

    @requires_permission(WORKER_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_offboarding_complete",
        summary="Complete the offboarding wizard: termination, final pay draft, ROE draft",
        request=OffboardingInput,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _valid(OffboardingInput, request.data)
        worker = live_worker(data.pop("worker"))
        plan = offboarding.Plan(**data)
        result = _service(offboarding.complete, worker, plan, request.user)
        body = offboarding_body(result.worker)
        body["result"] = {
            "checklist": str(result.checklist.public_id) if result.checklist else None,
            "final_run": offboarding.run_ref(result.run),
            "final_run_created": result.run_created,
            "roe": offboarding.roe_ref(result.roe),
            "roe_created": result.roe_created,
            "roe_missing": result.roe_missing,
            "skipped": result.skipped,
            "ticked": result.ticked,
        }
        return Response(body, status=status.HTTP_201_CREATED)


class OffboardingPreviewView(APIView):
    queryset = WorkerChecklist._base_manager.none()

    @requires_permission(WORKER_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="people_offboarding_preview",
        summary="The final-pay step for ?worker= and ?last_day=",
        parameters=[
            OpenApiParameter("worker", OpenApiTypes.UUID, required=True),
            OpenApiParameter("last_day", OpenApiTypes.DATE, required=True),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        worker = _worker_param(request)
        try:
            last_day = dt.date.fromisoformat(request.query_params.get("last_day", ""))
        except ValueError:
            raise drf_errors(
                DjangoValidationError(
                    {"last_day": DjangoValidationError(_("Choose the last day."), code="invalid")}
                )
            ) from None
        if last_day < worker.hire_date:
            raise drf_errors(
                DjangoValidationError(
                    {
                        "last_day": DjangoValidationError(
                            _("The last day can't be before the hire date."), code="invalid"
                        )
                    }
                )
            )
        found = offboarding.preview(worker, last_day)
        vacation = found["vacation"]
        return Response(
            {
                **found,
                "vacation": {
                    **vacation,
                    "amount": _money(vacation["amount"]),
                    "days": f"{vacation['days']:f}",
                }
                if vacation
                else None,
                "hours_after_last_day": str(found["hours_after_last_day"]),
            }
        )
