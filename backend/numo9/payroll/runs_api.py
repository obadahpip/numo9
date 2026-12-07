"""Pay-run endpoints, under ``/api/v1/o/<org>/payroll/`` — wizard steps 4–5 (N-02-T18) and the
full run API (N-02-T13).

- ``GET runs`` — the list (``status`` — one or more, comma-separated; ``run_type``; ``schedule``;
  ``q`` — the run number contains; ``year``; ``pay_date_from`` / ``pay_date_to``; ``ordering``
  ``-pay_date`` (default), ``pay_date``, ``-number``, ``number``; pages of ``limit`` 1–500 (100)
  from ``offset``) with counts by status for the list's chips. ``POST runs`` — a draft run:
  ``{"run_type": "regular", "schedule", "period_start"}`` → the schedule's period containing that
  day (``numo9.payroll.periods``), its holiday-adjusted pay date unless ``pay_date`` is given,
  populated (N-02-T07); or an off-cycle run ``{"run_type": "bonus" | "termination" |
  "correction", "pay_date", "workers": [ids], "note", "tax_method", "schedule"?}`` (N-02-T12).
  Permission ``payroll.runs.prepare``.
- ``GET runs/<id>`` — the run's summary: number, type, status, period (its number in the year
  and the extra-pay-date flag), pay date, totals (gross, deductions, net, employer cost,
  **approval amount** = gross + employer cost, cash needed), the **limit indicator** for the
  signed-in user, the approval history, the journal once posted, the result links (journal;
  the EFT file panel, the payroll register and the pay stubs once posted — N-06, N-05), allowed
  actions and what the user may do, and ``computed_with`` — the editions of the last calculation
  per province (from ``PayRun.constants_snapshot``, N-01-T04; null before one).
  ``DELETE runs/<id>`` discards a draft or calculated run (``payroll.runs.prepare``).
- ``GET runs/<id>/lines`` — the hours & earnings grid: one row per employee with pay basis,
  rate, days paid of days in the period, hours, figures and items, and ``statutory`` — the
  calculation status, the maxima reached and warnings (``review.line_statutory``, N-04-T26);
  with ``?review=1`` also ``review`` — the variance panel vs the last run (±15 %, new and leaving
  employees, those of the last run not on this one; ``review.variance``, N-02-T17);
  ``PATCH`` ``{"changes": [{"op": "set_hours" | "add_item" | "change_item" | "remove_item" |
  "add_worker" | "remove_line", …}]}``
  applies them all or none (the run becomes stale when calculated). ``payroll.runs.prepare``.
- ``GET runs/<id>/preflight`` — the pre-flight checklist (N-02-T06).
- ``POST runs/<id>/import-timesheets`` — the period's approved J-02 timesheet hours become the
  hourly employees' regular hours (``numo9.payroll.timesheet_import``, N-02-T16, gap-51); the
  answer is the import report and the grid. ``payroll.runs.prepare``.
- ``POST runs/<id>/calculate`` — ``numo9.payroll.statutory.orchestrator.calculate_run``: a
  regular run is (re)populated, then the registered ``CALCULATORS`` run on every line (N-04's
  statutory engine registers there) and the totals are summed, with the constants snapshot
  (N-04-T19); a run of more than ``ASYNC_LINES`` employees is calculated by the background job
  ``numo9.payroll.calculate_run`` instead — 202 ``{"job": {"id", "status"}, "run",
  "employees"}``; ``submit`` (``payroll.runs.prepare``);
  ``approve`` (within the limit; over it, 403 ``approval.limit_exceeded`` with the next approvers
  and ``routed: true``; ``payroll.runs.approve``); ``send-back`` ``{reason}``
  (``payroll.runs.approve``); ``post`` ``{"confirmation": "2026-25", "idempotency_key"}`` (typed
  run number, posts once — ``created: false`` on a repeat; ``payroll.runs.post``); ``mark-paid``
  and ``reverse`` ``{reason, date?}`` → the reversal run (``payroll.runs.post``).

Feature keys ``payroll.core.read`` / ``payroll.core.write`` (402 without Payroll). Refusals of the
run rules: 409 with ``{"code", "detail"}``; input errors 400. Another organisation's run is a 404.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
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
from numo9.tenancy.context import current_org

from . import approvals
from .models import ApprovalAction, PayRun, PayRunApproval, PayRunStatus, PayRunType
from .permissions import RUNS_APPROVE, RUNS_POST, RUNS_PREPARE, RUNS_VIEW
from .posting import post
from .runs import PayRunRefused, allowed_actions
from .statutory.orchestrator import ASYNC_LINES

READ = "payroll.core.read"
WRITE = "payroll.core.write"

#: Result links of the post step: (key, the deliverable that makes it available).
RESULT_LINKS: tuple[tuple[str, str], ...] = (
    ("journal", ""),
    ("register", ""),  # N-05: the payroll register of the run, once posted
    ("eft", ""),  # N-06: the direct-deposit file panel of step 5, once the run is posted
    ("stubs", ""),  # N-05: the run's pay stubs, once posted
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
            # N-10-T04: the practice the person acted for, if any.
            "on_behalf_of": (
                {"id": str(step.practice.public_id), "name": step.practice.name}
                if step.practice_id
                else None
            ),
        }
        for step in PayRunApproval.objects.filter(run=run)
        .select_related("actor", "practice")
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
        elif key == "eft":
            links.append(
                {
                    "key": key,
                    "available": posted,
                    "available_after": None,
                    "href": (
                        f"/o/{run.organisation.public_id}/payroll/runs/{run.public_id}#eft-file"
                        if posted
                        else None
                    ),
                }
            )
        elif key == "register":
            links.append(
                {
                    "key": key,
                    "available": posted,
                    "available_after": None,
                    "href": (
                        f"/o/{run.organisation.public_id}/payroll/register?run={run.number}"
                        if posted
                        else None
                    ),
                }
            )
        elif key == "stubs":
            links.append(
                {
                    "key": key,
                    "available": posted,
                    "available_after": None,
                    "href": (
                        f"/o/{run.organisation.public_id}/payroll/runs/{run.public_id}/stubs"
                        if posted
                        else None
                    ),
                }
            )
        else:
            links.append({"key": key, "available": False, "available_after": after, "href": None})
    return links


def _period(run: PayRun) -> dict[str, Any] | None:
    """The regular run's period: its number among the year's pay dates, the extra flag."""
    if run.schedule is None or run.run_type != PayRunType.REGULAR:
        return None
    from .periods import period_containing

    found = period_containing(run.schedule, run.period_start)
    return {
        "number": found.number,
        "pay_dates_in_year": found.pay_dates_in_year,
        "periods_per_year": found.periods_per_year,
        "extra": found.extra,
        "scheduled_pay_date": found.pay_date.isoformat(),
    }


def summary(run: PayRun, user: Any) -> dict[str, Any]:
    organisation = run.organisation
    may = {
        "approve": bool(user and has_perm(user, organisation, RUNS_APPROVE.key)),
        "post": bool(user and has_perm(user, organisation, RUNS_POST.key)),
        "prepare": bool(user and has_perm(user, organisation, RUNS_PREPARE.key)),
        # N-06: create / download the direct-deposit file (numo9.eft.permissions).
        "eft": bool(user and has_perm(user, organisation, "payroll.eft.generate")),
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
        "period": _period(run),
        "note": run.note,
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
        "computed_with": computed_with(run),
    }


def computed_with(run: PayRun) -> dict[str, Any] | None:
    """The "computed with edition X" stamp (N-12 rule, N-01-T04): the editions the last
    calculation used, per province, from the run's constants snapshot; None before a calculation."""
    snap = run.constants_snapshot or {}
    if not snap.get("editions") and not snap.get("missing"):
        return None
    return {
        "calculated_at": snap.get("calculated_at"),
        "editions": [
            {
                "province": province,
                "id": row["public_id"],
                "name": row["name"],
                "effective_from": row["effective_from"],
                "employees": row["lines"],
            }
            for province, row in sorted(snap.get("editions", {}).items())
        ],
        "missing": sorted(snap.get("missing", {})),
        # N-12-T10: the last recomputation after an activation — the difference report.
        "recompute": snap.get("recompute"),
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

    @requires_permission(RUNS_PREPARE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_run_discard",
        summary="Discard a draft or calculated pay run (it frees its period)",
        responses={204: None, 409: OpenApiTypes.OBJECT},
    )
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        from .runs import discard

        try:
            discard(_run(public_id), acting_user())
        except PayRunRefused as error:
            return refused(error)
        return Response(status=status.HTTP_204_NO_CONTENT)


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


# ---- the full run API (N-02-T13) ---------------------------------------------------------------

DEFAULT_LIMIT, MAX_LIMIT = 100, 500
ORDERINGS: dict[str, tuple[str, ...]] = {
    "-pay_date": ("-pay_date", "-year", "-sequence"),
    "pay_date": ("pay_date", "year", "sequence"),
    "-number": ("-year", "-sequence"),
    "number": ("year", "sequence"),
}


def _bad(field: str, message: str, code: str = "invalid") -> serializers.ValidationError:
    return serializers.ValidationError({field: [serializers.ErrorDetail(message, code=code)]})


def run_row(run: PayRun) -> dict[str, Any]:
    """A run in the list."""
    return {
        "id": str(run.public_id),
        "number": run.number,
        "run_type": run.run_type,
        "run_type_label": str(PayRunType(run.run_type).label),
        "status": run.status,
        "status_label": str(PayRunStatus(run.status).label),
        "stale": run.stale,
        "schedule": (
            {"id": str(run.schedule.public_id), "name": run.schedule.name}
            if run.schedule is not None
            else None
        ),
        "period_start": run.period_start.isoformat(),
        "period_end": run.period_end.isoformat(),
        "pay_date": run.pay_date.isoformat(),
        "employees": getattr(run, "employee_count", None),
        "gross": _money(run.gross),
        "net": _money(run.net),
        "approval_amount": _money(run.approval_amount),
        "created_at": run.created_at.isoformat(),
    }


def _date(value: str | None, field: str) -> Any:
    if not value:
        return None
    import datetime as dt

    try:
        return dt.date.fromisoformat(value)
    except ValueError as error:
        raise _bad(field, _("Use a date like 2026-12-11.")) from error


class RunCreateInput(serializers.Serializer[Any]):
    run_type = serializers.ChoiceField(
        choices=[(t, t) for t in PayRunType.values if t != PayRunType.REVERSAL],
        default=PayRunType.REGULAR,
    )
    schedule = serializers.UUIDField(required=False, allow_null=True)
    period_start = serializers.DateField(required=False, allow_null=True)
    period_end = serializers.DateField(required=False, allow_null=True)
    pay_date = serializers.DateField(required=False, allow_null=True)
    workers = serializers.ListField(child=serializers.UUIDField(), required=False, default=list)
    note = serializers.CharField(required=False, allow_blank=True, default="", max_length=500)
    tax_method = serializers.ChoiceField(
        choices=[("periodic", "periodic"), ("bonus", "bonus")], required=False, allow_null=True
    )


class PayRunListView(APIView):
    queryset = PayRun._base_manager.none()

    @requires_permission(RUNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_runs_list",
        summary="Pay runs, filtered, with counts by status",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from django.db.models import Count

        params = request.query_params
        rows = PayRun.objects.filter(deleted_at__isnull=True).select_related("schedule")
        if params.get("run_type"):
            rows = rows.filter(run_type__in=params["run_type"].split(","))
        if params.get("schedule"):
            rows = rows.filter(schedule__public_id=params["schedule"])
        if params.get("year", "").isdigit():
            rows = rows.filter(year=int(params["year"]))
        if params.get("pay_date_from"):
            rows = rows.filter(pay_date__gte=_date(params["pay_date_from"], "pay_date_from"))
        if params.get("pay_date_to"):
            rows = rows.filter(pay_date__lte=_date(params["pay_date_to"], "pay_date_to"))
        q = (params.get("q") or "").strip()
        if q:
            year, _sep, seq = q.partition("-")
            if year.isdigit() and seq.isdigit():
                rows = rows.filter(year=int(year), sequence=int(seq))
            elif q.isdigit():
                rows = rows.filter(sequence=int(q))
            else:
                rows = rows.filter(schedule__name__icontains=q)
        counts = {row["status"]: row["n"] for row in rows.values("status").annotate(n=Count("id"))}
        statuses = [x for x in (params.get("status") or "").split(",") if x]
        if statuses:
            rows = rows.filter(status__in=statuses)
        ordering = ORDERINGS.get(params.get("ordering") or "-pay_date", ORDERINGS["-pay_date"])
        try:
            limit = max(1, min(int(params.get("limit") or DEFAULT_LIMIT), MAX_LIMIT))
            offset = max(0, int(params.get("offset") or 0))
        except ValueError as error:
            raise _bad("limit", _("Use whole numbers for limit and offset.")) from error
        total = rows.count()
        page = rows.annotate(employee_count=Count("lines")).order_by(*ordering)[
            offset : offset + limit
        ]
        return Response(
            {
                "count": total,
                "status_counts": {key: counts.get(key, 0) for key in PayRunStatus.values},
                "results": [run_row(r) for r in page],
            }
        )

    @requires_permission(RUNS_PREPARE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_runs_create",
        summary="Create a draft pay run (regular for a period, or off-cycle)",
        request=RunCreateInput,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from django.core.exceptions import ValidationError as DjangoValidationError
        from django.db import IntegrityError

        from numo9.contacts.api import drf_errors
        from numo9.people.models import Worker

        from .models import PaySchedule
        from .offcycle import create_off_cycle_run
        from .periods import period_containing
        from .population import create_regular_run

        payload = RunCreateInput(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        user = acting_user()
        schedule = None
        if data.get("schedule"):
            schedule = PaySchedule.objects.filter(
                public_id=data["schedule"], deleted_at__isnull=True
            ).first()
            if schedule is None:
                raise _bad("schedule", _("Choose one of this organisation's pay schedules."))
        try:
            if data["run_type"] == PayRunType.REGULAR:
                if schedule is None:
                    raise _bad("schedule", _("A regular pay run belongs to a pay schedule."))
                if not schedule.active:
                    raise _bad("schedule", _("This pay schedule is inactive: activate it first."))
                if data.get("period_start") is None:
                    raise _bad("period_start", _("Choose the pay period."))
                period = period_containing(schedule, data["period_start"])
                if (
                    PayRun.objects.filter(
                        schedule=schedule,
                        run_type=PayRunType.REGULAR,
                        period_start=period.start,
                        period_end=period.end,
                        deleted_at__isnull=True,
                    )
                    .exclude(status=PayRunStatus.VOIDED)
                    .exists()
                ):
                    return Response(
                        {
                            "code": "payroll.run.period_taken",
                            "detail": _(
                                "There's already a regular pay run for %(start)s – %(end)s on "
                                "this schedule."
                            )
                            % {"start": period.start.isoformat(), "end": period.end.isoformat()},
                        },
                        status=status.HTTP_409_CONFLICT,
                    )
                run = create_regular_run(
                    schedule,
                    period.start,
                    period.end,
                    data.get("pay_date") or period.pay_date,
                    user=user,
                )
            else:
                if data.get("pay_date") is None:
                    raise _bad("pay_date", _("Choose the pay date."))
                workers = list(Worker.objects.filter(public_id__in=data["workers"]))
                if len(workers) != len(set(data["workers"])):
                    raise _bad("workers", _("Choose employees of this organisation."))
                run = create_off_cycle_run(
                    current_org(),
                    data["run_type"],
                    data["pay_date"],
                    workers=workers,
                    schedule=schedule,
                    period_start=data.get("period_start"),
                    period_end=data.get("period_end"),
                    tax_method=data.get("tax_method"),
                    note=data["note"],
                    user=user,
                )
        except PayRunRefused as error:
            return refused(error)
        except DjangoValidationError as error:
            raise drf_errors(error) from error
        except IntegrityError:
            return Response(
                {
                    "code": "payroll.run.period_taken",
                    "detail": _("There's already a regular pay run for this period."),
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response(summary(run, user), status=status.HTTP_201_CREATED)


# ---- the grid ----------------------------------------------------------------------------------


def _item_json(item: Any) -> dict[str, Any]:
    return {
        "id": str(item.public_id),
        "kind": item.kind,
        "code": item.code,
        "description": item.description,
        "quantity": None if item.quantity is None else f"{item.quantity:.2f}",
        "rate": None if item.rate is None else f"{item.rate:.4f}",
        "amount": _money(item.amount),
        "manual": item.manual,
    }


def grid(run: PayRun, *, review: bool = False) -> dict[str, Any]:
    from .models import PayRunLine
    from .review import line_statutory, variance

    lines = (
        PayRunLine.objects.filter(run=run)
        .select_related("worker", "department")
        .prefetch_related("items")
        .order_by("worker__legal_last_name", "worker__legal_first_name", "id")
    )
    answer: dict[str, Any] = {
        "run": {
            "id": str(run.public_id),
            "number": run.number,
            "status": run.status,
            "stale": run.stale,
            "editable": run.status in ("draft", "calculated"),
        },
        "lines": [
            {
                "id": str(line.public_id),
                "worker": {
                    "id": str(line.worker.public_id),
                    "name": line.worker.display_name,
                    "employee_number": line.worker.employee_number,
                },
                "province": line.province,
                "department": line.department.name if line.department else None,
                "pay_basis": line.pay_basis,
                "rate": None if line.rate is None else f"{line.rate:.4f}",
                "hours": f"{line.hours:.2f}",
                "days_paid": line.days_paid,
                "days_in_period": line.days_in_period,
                "gross": _money(line.gross),
                "benefits": _money(line.benefits),
                "employee_deductions": _money(line.employee_deductions),
                "employer_contributions": _money(line.employer_contributions),
                "net": _money(line.net),
                "items": [_item_json(i) for i in line.items.all()],
                "statutory": line_statutory(line.trace),
            }
            for line in lines
        ],
        "totals": {
            "gross": _money(run.gross),
            "employee_deductions": _money(run.employee_deductions),
            "employer_contributions": _money(run.employer_contributions),
            "net": _money(run.net),
        },
    }
    if review:
        answer["review"] = variance(run)
    return answer


class ChangeInput(serializers.Serializer[Any]):
    op = serializers.ChoiceField(
        choices=[
            (o, o)
            for o in (
                "set_hours",
                "add_item",
                "change_item",
                "remove_item",
                "add_worker",
                "remove_line",
            )
        ]
    )
    line = serializers.UUIDField(required=False)
    item = serializers.UUIDField(required=False)
    worker = serializers.UUIDField(required=False)
    hours = serializers.DecimalField(max_digits=8, decimal_places=2, required=False, min_value=0)
    kind = serializers.ChoiceField(
        choices=[("earning", "earning"), ("deduction", "deduction"), ("benefit", "benefit")],
        required=False,
    )
    code = serializers.SlugField(max_length=40, required=False)
    description = serializers.CharField(max_length=200, required=False, allow_blank=True)
    quantity = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, allow_null=True
    )
    rate = serializers.DecimalField(
        max_digits=14, decimal_places=4, required=False, allow_null=True
    )
    amount = serializers.DecimalField(max_digits=18, decimal_places=2, required=False)


class GridInput(serializers.Serializer[Any]):
    changes = ChangeInput(many=True)


def _apply(run: PayRun, change: dict[str, Any], index: int) -> None:
    from decimal import ROUND_HALF_UP, Decimal

    from numo9.people.models import Worker

    from . import runs as machine
    from .models import PayBasis, PayItemKind, PayRunItem, PayRunLine
    from .population import REGULAR_CODES, add_worker

    def need(field: str) -> Any:
        if change.get(field) in (None, ""):
            raise _bad(f"changes.{index}.{field}", _("This field is required."), "required")
        return change[field]

    def line_of() -> PayRunLine:
        found: PayRunLine | None = PayRunLine.objects.filter(
            run=run, public_id=need("line")
        ).first()
        if found is None:
            raise _bad(f"changes.{index}.line", _("This employee isn't in the run."))
        return found

    def item_of() -> PayRunItem:
        found: PayRunItem | None = PayRunItem.objects.filter(
            line__run=run, public_id=need("item")
        ).first()
        if found is None:
            raise _bad(f"changes.{index}.item", _("This item isn't in the run."))
        return found

    op = change["op"]
    if op == "set_hours":
        line = line_of()
        hours = Decimal(need("hours"))
        if line.pay_basis != PayBasis.HOURLY:
            raise _bad(
                f"changes.{index}.hours",
                _("Only hourly employees are paid by the hour; change a salaried amount instead."),
            )
        rate = Decimal(line.rate or 0)
        amount = (hours * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        regular = line.items.filter(
            kind=PayItemKind.EARNING, code=REGULAR_CODES[PayBasis.HOURLY]
        ).first()
        if regular is None:
            machine.add_item(
                line,
                kind=PayItemKind.EARNING,
                code=REGULAR_CODES[PayBasis.HOURLY],
                amount=amount,
                quantity=hours,
                rate=rate,
                description=_("Regular hours"),
            )
        else:
            machine.change_item(regular, quantity=hours, rate=rate, amount=amount)
            if not regular.manual:
                PayRunItem.objects.filter(pk=regular.pk).update(manual=True)
        PayRunLine.objects.filter(pk=line.pk).update(hours=hours)
    elif op == "add_item":
        line = line_of()
        machine.add_item(
            line,
            kind=need("kind"),
            code=need("code"),
            amount=Decimal(need("amount")),
            description=change.get("description", ""),
            quantity=change.get("quantity"),
            rate=change.get("rate"),
        )
    elif op == "change_item":
        item = item_of()
        fields = {
            k: change[k] for k in ("amount", "quantity", "rate", "description") if k in change
        }
        if not fields:
            raise _bad(f"changes.{index}.amount", _("Say what changes."), "required")
        machine.change_item(item, **fields)
        if not item.manual:
            PayRunItem.objects.filter(pk=item.pk).update(manual=True)
    elif op == "remove_item":
        machine.remove_item(item_of())
    elif op == "add_worker":
        worker = Worker.objects.filter(public_id=need("worker"), deleted_at__isnull=True).first()
        if worker is None:
            raise _bad(f"changes.{index}.worker", _("Choose an employee of this organisation."))
        add_worker(run, worker)
    elif op == "remove_line":
        machine.remove_line(line_of())


class PayRunLinesView(APIView):
    queryset = PayRun._base_manager.none()

    @requires_permission(RUNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_run_lines",
        summary="The run's hours and earnings grid (?review=1: with the variance panel)",
        parameters=[
            OpenApiParameter(
                "review",
                OpenApiTypes.BOOL,
                description="Add the variance panel vs the last run (wizard step 3)",
            )
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        review = request.query_params.get("review", "") in ("1", "true")
        return Response(grid(_run(public_id), review=review))

    @requires_permission(RUNS_PREPARE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_run_lines_update",
        summary="Change hours, items and employees of a draft or calculated run (all or none)",
        request=GridInput,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        from django.db import transaction

        run = _run(public_id)  # another organisation's run: 404 before any validation
        payload = GridInput(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                for index, change in enumerate(payload.validated_data["changes"]):
                    _apply(run, change, index)
        except PayRunRefused as error:
            return refused(error)
        run.refresh_from_db()
        return Response(grid(run))


class PayRunPreflightView(APIView):
    queryset = PayRun._base_manager.none()

    @requires_permission(RUNS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_run_preflight",
        summary="The run's pre-flight checklist (fix / check / passed, each with its fix link)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from .preflight import run_preflight

        return Response(run_preflight(_run(public_id)).as_dict())


class ReasonInput(serializers.Serializer[Any]):
    reason = serializers.CharField(allow_blank=True, default="", max_length=500)
    date = serializers.DateField(required=False, allow_null=True)


def _act(action: str, run: PayRun, user: Any, data: dict[str, Any]) -> PayRun:
    from . import runs as machine
    from .reversal import reverse

    if action == "calculate":
        from .statutory.orchestrator import calculate_run

        return calculate_run(run, user)
    if action == "submit":
        return approvals.submit_for_approval(run, user)
    if action == "send_back":
        return approvals.send_back(run, user, data.get("reason", ""))
    if action == "mark_paid":
        return machine.mark_paid(run, user)
    if action == "reverse":
        return reverse(run, user, data.get("reason", ""), date=data.get("date"))
    raise ValueError(action)  # pragma: no cover


def _start_calculation(run: PayRun, user: Any) -> Response:
    """A large run is calculated by the background job (N-04-T19): 202 with the job."""
    from .statutory.orchestrator import start_calculation

    try:
        job = start_calculation(run, user)
    except PayRunRefused as error:
        return refused(error)
    return Response(
        {
            "job": {"id": str(job.public_id), "status": job.status},
            "run": str(run.public_id),
            "employees": run.lines.count(),
        },
        status=status.HTTP_202_ACCEPTED,
    )


def _action_view(action: str, permission: str, summary_text: str) -> type[APIView]:
    with_reason = action in ("send_back", "reverse")

    class ActionView(APIView):
        queryset = PayRun._base_manager.none()

        @requires_permission(permission)
        @requires_feature(WRITE)
        @extend_schema(
            operation_id=f"payroll_run_{action}",
            summary=summary_text,
            request=ReasonInput if with_reason else None,
            responses={
                200: OpenApiTypes.OBJECT,
                201: OpenApiTypes.OBJECT,
                202: OpenApiTypes.OBJECT,
                409: OpenApiTypes.OBJECT,
            },
        )
        def post(self, request: Request, org: Any, public_id: Any) -> Response:
            run = _run(public_id)
            data: dict[str, Any] = {}
            if with_reason:
                payload = ReasonInput(data=request.data)
                payload.is_valid(raise_exception=True)
                data = dict(payload.validated_data)
            user = acting_user()
            if action == "calculate" and run.lines.count() > ASYNC_LINES:
                return _start_calculation(run, user)
            try:
                result = _act(action, run, user, data)
            except PayRunRefused as error:
                return refused(error)
            code = status.HTTP_201_CREATED if action == "reverse" else status.HTTP_200_OK
            return Response(summary(_run(result.public_id), user), status=code)

    ActionView.__name__ = ActionView.__qualname__ = (
        "PayRun" + "".join(p.title() for p in action.split("_")) + "View"
    )
    return ActionView


PayRunCalculateView = _action_view(
    "calculate", RUNS_PREPARE.key, "Populate (regular runs) and calculate a pay run"
)
PayRunSubmitView = _action_view(
    "submit", RUNS_PREPARE.key, "Submit a calculated pay run for approval"
)
PayRunSendBackView = _action_view(
    "send_back", RUNS_APPROVE.key, "Send a submitted or approved pay run back, with a reason"
)
PayRunMarkPaidView = _action_view("mark_paid", RUNS_POST.key, "Mark a posted pay run as paid")
PayRunReverseView = _action_view(
    "reverse", RUNS_POST.key, "Reverse a posted pay run (a linked reversal run negates it)"
)


class PayRunImportTimesheetsView(APIView):
    queryset = PayRun._base_manager.none()

    @requires_permission(RUNS_PREPARE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_run_import_timesheets",
        summary="Bring the period's approved timesheet hours into the run (gap-51)",
        request=None,
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .timesheet_import import import_timesheets

        run = _run(public_id)
        try:
            report = import_timesheets(run, acting_user())
        except PayRunRefused as error:
            return refused(error)
        run.refresh_from_db()
        return Response({"imported": [r.as_dict() for r in report], **grid(run)})
