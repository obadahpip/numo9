"""Pay-run endpoints for wizard steps 4–5 (N-02-T18), under ``/api/v1/o/<org>/payroll/``.

Only what the approve and post steps need; the full run API (list, create, lines, calculate,
submit, reverse — N-02-T13) comes later on the same routes and keys.

- ``GET runs/<id>`` — the run's summary: number, type, status, period, pay date, totals (gross,
  deductions, net, employer cost, **approval amount** = gross + employer cost, cash needed), the
  **limit indicator** for the signed-in user (their pay-run limit, within it or not, whether they
  prepared the run, who may approve), the approval history, the journal once posted, and the
  result links (journal; register, EFT file and stubs shown as not available yet — N-05 / N-06),
  allowed actions. Permission ``payroll.runs.view``; feature ``payroll.core.read``.
- ``POST runs/<id>/approve`` — approve within the limit (``numo9.payroll.approvals``): 403
  ``approval.self_approval`` for the preparer; over the limit the run is **sent to the next
  approvers** (notified) and the answer is 403 ``approval.limit_exceeded`` with ``limit``,
  ``approvers`` and ``routed: true``. Permission ``payroll.runs.approve``; feature
  ``payroll.core.write``.
- ``POST runs/<id>/post`` ``{"confirmation": "2026-25", "idempotency_key": "…"}`` — the typed
  confirmation must be the run's number (``payroll.run.confirmation``, 400); posts once
  (``numo9.payroll.posting``): a repeated request (same key, by default the run's own) answers the
  same result with ``created: false``; 409 ``lock.violation`` for a locked pay date, 409
  ``payroll.*`` for the run's state or a missing GL mapping. Permission ``payroll.runs.post``;
  feature ``payroll.core.write``.

Refusals of the run rules: 409 with ``{"code", "detail"}``. Another organisation's run is a 404.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.orgsettings.locks import acting_user
from numo9.rbac.approvals import ApprovalLimitExceeded
from numo9.rbac.drf import requires_permission
from numo9.rbac.resolver import has_perm

from . import approvals
from .models import ApprovalAction, PayRun, PayRunApproval, PayRunStatus
from .permissions import RUNS_APPROVE, RUNS_POST, RUNS_VIEW
from .posting import post
from .runs import PayRunRefused, allowed_actions

READ = "payroll.core.read"
WRITE = "payroll.core.write"

#: Result links of the post step: (key, the deliverable that makes it available).
RESULT_LINKS: tuple[tuple[str, str], ...] = (
    ("journal", ""),
    ("register", "N-05"),
    ("eft", "N-06"),
    ("stubs", "N-05"),
)


def _run(public_id: Any) -> PayRun:
    found: PayRun | None = (
        PayRun.objects.filter(public_id=public_id, deleted_at__isnull=True)
        .select_related("schedule", "journal", "reverses", "approved_by", "posted_by")
        .first()
    )
    if found is None:
        raise NotFound(_("There's no pay run with this id in this organisation."))
    return found


def _money(value: Any) -> str:
    return f"{value:.2f}"


def _name(user: Any) -> str | None:
    if user is None:
        return None
    return str(getattr(user, "name", "") or getattr(user, "email", ""))


def _history(run: PayRun) -> list[dict[str, Any]]:
    return [
        {
            "action": step.action,
            "label": str(ApprovalAction(step.action).label),
            "by": _name(step.actor),
            "at": step.created_at.isoformat(),
            "amount": _money(step.amount),
            "limit": None if step.limit is None else _money(step.limit),
            "approvers": step.approvers,
            "reason": step.reason,
        }
        for step in PayRunApproval.objects.filter(run=run)
        .select_related("actor")
        .order_by("created_at", "id")
    ]


def _links(run: PayRun) -> list[dict[str, Any]]:
    posted = run.journal is not None
    links: list[dict[str, Any]] = []
    for key, after in RESULT_LINKS:
        if key == "journal":
            links.append(
                {
                    "key": key,
                    "available": posted,
                    "available_after": None,
                    "href": (
                        f"/o/{run.organisation.public_id}/accounting/journals/"
                        f"{run.journal.public_id}"
                        if run.journal is not None
                        else None
                    ),
                }
            )
        else:
            links.append({"key": key, "available": False, "available_after": after, "href": None})
    return links


def summary(run: PayRun, user: Any) -> dict[str, Any]:
    organisation = run.organisation
    may = {
        "approve": bool(user and has_perm(user, organisation, RUNS_APPROVE.key)),
        "post": bool(user and has_perm(user, organisation, RUNS_POST.key)),
    }
    journal = run.journal
    reversal = PayRun._base_manager.filter(reverses=run).first()
    return {
        "id": str(run.public_id),
        "number": run.number,
        "run_type": run.run_type,
        "status": run.status,
        "status_label": str(PayRunStatus(run.status).label),
        "tax_method": run.tax_method,
        "off_cycle": run.is_off_cycle,
        "stale": run.stale,
        "schedule": (
            {"id": str(run.schedule.public_id), "name": run.schedule.name}
            if run.schedule is not None
            else None
        ),
        "period_start": run.period_start.isoformat(),
        "period_end": run.period_end.isoformat(),
        "pay_date": run.pay_date.isoformat(),
        "employees": run.lines.count(),
        "totals": {
            "gross": _money(run.gross),
            "benefits": _money(run.benefits),
            "employee_deductions": _money(run.employee_deductions),
            "employer_contributions": _money(run.employer_contributions),
            "net": _money(run.net),
            "approval_amount": _money(run.approval_amount),
            "cash_needed": _money(run.gross + run.employer_contributions),
        },
        "confirmation": run.number,
        "approval": approvals.approval_status(run, user),
        "history": _history(run),
        "approved_by": _name(run.approved_by),
        "posted_by": _name(run.posted_by),
        "posted_at": run.posted_at.isoformat() if run.posted_at else None,
        "journal": (
            {
                "id": str(journal.public_id),
                "number": journal.number,
                "date": journal.date.isoformat(),
            }
            if journal is not None
            else None
        ),
        "links": _links(run),
        "reverses": (
            {"id": str(run.reverses.public_id), "number": run.reverses.number}
            if run.reverses is not None
            else None
        ),
        "reversal": (
            {"id": str(reversal.public_id), "number": reversal.number}
            if reversal is not None
            else None
        ),
        "allowed_actions": allowed_actions(run),
        "can": may,
    }


def refused(error: PayRunRefused) -> Response:
    message = error.message % error.params if error.params else error.message
    return Response({"code": error.code, "detail": str(message)}, status=status.HTTP_409_CONFLICT)


def limit_refused(error: ApprovalLimitExceeded) -> Response:
    extra = error.extra or {}
    return Response(
        {
            "code": "approval.limit_exceeded" if extra.get("limit") else "approval.no_limit",
            "detail": str(error.detail),
            "amount": extra.get("amount"),
            "limit": extra.get("limit"),
            "approvers": extra.get("approvers", []),
            "routed": True,
        },
        status=status.HTTP_403_FORBIDDEN,
    )


class PostSerializer(serializers.Serializer[Any]):
    confirmation = serializers.CharField(allow_blank=True, default="")
    idempotency_key = serializers.CharField(allow_blank=True, default="", max_length=120)


class PayRunSummaryView(APIView):
    queryset = PayRun._base_manager.none()

    @requires_permission(RUNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_run_summary",
        summary="A pay run's summary for the approve and post steps",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(summary(_run(public_id), acting_user()))


class PayRunApproveView(APIView):
    queryset = PayRun._base_manager.none()

    @requires_permission(RUNS_APPROVE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_run_approve",
        summary="Approve a pay run within your limit (over it, it goes to the next approver)",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 403: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        user = acting_user()
        try:
            run = approvals.approve(_run(public_id), user)
        except ApprovalLimitExceeded as error:
            return limit_refused(error)
        except PayRunRefused as error:
            return refused(error)
        return Response(summary(run, user))


class PayRunPostView(APIView):
    queryset = PayRun._base_manager.none()

    @requires_permission(RUNS_POST.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_run_post",
        summary="Post an approved pay run as one payroll journal (once)",
        request=PostSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        payload = PostSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        user = acting_user()
        run = _run(public_id)
        if run.status not in (PayRunStatus.POSTED, PayRunStatus.PAID) and (
            data["confirmation"].strip() != run.number
        ):
            return Response(
                {
                    "code": "payroll.run.confirmation",
                    "confirmation": [
                        _("Type the run number %(number)s to confirm the posting.")
                        % {"number": run.number}
                    ],
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        key = data["idempotency_key"] or request.headers.get("Idempotency-Key", "")
        try:
            result = post(run, user, idempotency_key=key)
        except PayRunRefused as error:
            return refused(error)
        return Response({**summary(result.run, user), "created": result.created})
