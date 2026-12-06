"""Worker-classification API (N-11-T08), under ``/api/v1/o/<org>/people/classifications``.

- ``classifications`` — ``GET`` assessments (``worker``, ``status`` draft / determined), latest
  first; ``POST {worker}`` starts a draft against the factor set in force (201), or returns the
  worker's open draft (200);
- ``classifications/guidance?worker=`` — the disclaimer and guidance copy and the localised
  questionnaire of the set in force (Québec notes when the worker's province is QC), each Yes / No
  saying which side it points to — what the questionnaire shows before a draft exists;
- ``classifications/badges`` — the classification badge of every live worker that has one
  (``state`` filter): ``undecided`` (contractor without a determination), ``in_progress`` (a draft,
  answered / total), ``employee`` / ``contractor`` (the determination in force today, with its
  date), ``needs_review`` (a reassessment started, or the determination was made against an older
  factor-set version). Employees without any assessment have no badge;
- ``classifications/history?worker=`` — the worker's determinations (latest first: outcome,
  treatment, effective date, type before, suggestion at the time and whether the choice differed,
  reason, who and when), the type and treatment in force today, the open draft and the badge;
- ``classifications/<id>`` — ``GET`` the assessment: questionnaire, answers (with evidence counts),
  progress per factor, the suggestion (worked out from the saved answers, never stored by a
  read), the determination; ``DELETE`` discards a draft (409 once determined);
- ``classifications/<id>/answers/<question>`` — ``PUT {answer: yes | no | not_sure, note}``
  records or replaces an answer, ``DELETE`` clears it (draft only);
- ``classifications/<id>/answers/<question>/evidence`` — ``GET`` the answer's evidence files,
  ``POST {document}`` attaches an uploaded document (A-06; quarantined refused; draft only);
- ``classifications/<id>/suggestion`` — ``POST`` stores the suggestion from the saved answers;
- ``classifications/<id>/determination`` — ``POST {determination, effective_from, reason}``: the
  user's determination (``numo9.people.classification.determine``: audited with the IP; the
  worker type and payroll treatment follow).

Feature keys ``payroll.classification.read`` / ``.write`` (402 naming Payroll); permissions
``payroll.classification.view`` / ``.edit`` / ``.determine``. Validation refusals keep the
service's field names; another organisation's assessment or worker is a 404.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.audit.context import client_ip
from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.rbac.drf import requires_permission

from . import classification as service
from .classification_copy import factor_set_copy, guidance, localise, rationale_lines
from .classification_engine import Result, answers_of, apply_suggestion, rationale_json, suggest
from .classification_models import (
    Answer,
    AssessmentStatus,
    ClassificationAssessment,
    ClassificationFactorSet,
    FactorAnswer,
    Suggestion,
    current_set,
)
from .models import Worker, WorkerType
from .permissions import CLASSIFICATION_DETERMINE, CLASSIFICATION_EDIT, CLASSIFICATION_VIEW
from .reveal_api import live_worker

READ = "payroll.classification.read"
WRITE = "payroll.classification.write"
BADGE_STATES = ("undecided", "in_progress", "employee", "contractor", "needs_review")


def _today() -> dt.date:
    return timezone.localdate()


def _assessment(public_id: Any) -> ClassificationAssessment:
    try:
        found: ClassificationAssessment | None = (
            ClassificationAssessment.objects.select_related("worker", "factor_set", "determined_by")
            .filter(public_id=public_id, deleted_at__isnull=True)
            .first()
        )
    except DjangoValidationError:
        found = None
    if found is None:
        raise NotFound
    return found


def _worker_param(request: Request, required: bool = True) -> Worker | None:
    raw = request.query_params.get("worker")
    if not raw:
        if not required:
            return None
        raise drf_errors(
            DjangoValidationError(
                {"worker": DjangoValidationError(_("Choose a worker."), code="required")}
            )
        )
    return live_worker(raw)


def _quebec(worker: Worker) -> bool:
    from .provinces import current_province

    return current_province(worker, _today()) == "QC"


def _service(call: Any, *args: Any, **kwargs: Any) -> Any:
    try:
        return call(*args, **kwargs)
    except DjangoValidationError as error:
        raise drf_errors(error) from error


# ---- output ------------------------------------------------------------------------------------


def _who(user: Any) -> dict[str, str] | None:
    if user is None:
        return None
    return {"id": str(getattr(user, "public_id", user.pk)), "name": user.name or user.email}


def questionnaire(factor_set: ClassificationFactorSet, quebec: bool) -> dict[str, Any]:
    """The localised questionnaire with, per question, the side each answer points to."""
    body = factor_set_copy(factor_set, quebec=quebec)
    sides: dict[str, dict[str, str]] = {}
    for question in factor_set.questions():
        sides[question.code] = {
            value: question.indicator(value)[0] for value in (Answer.YES, Answer.NO)
        }
    for factor in body["factors"]:
        for question in factor["questions"]:
            question["points_to"] = sides.get(question["code"], {})
    body["code"] = factor_set.code
    body["lean_threshold"] = f"{factor_set.lean_threshold:.3f}"
    body["client_confirmed"] = factor_set.client_confirmed
    return body


def suggestion_body(result: Result) -> dict[str, Any]:
    items = rationale_json(result)
    return {
        "outcome": result.outcome,
        "outcome_label": str(Suggestion(result.outcome).label),
        "employee_points": result.employee_points,
        "contractor_points": result.contractor_points,
        "threshold": f"{result.threshold:.3f}",
        "employee_share": None
        if result.share("employee") is None
        else f"{result.share('employee'):.3f}",
        "contractor_share": None
        if result.share("contractor") is None
        else f"{result.share('contractor'):.3f}",
        "answered": result.answered,
        "total": result.total,
        "missing_factors": result.missing_factors,
        "why": [
            {
                "kind": item["kind"],
                "factor": item["factor"],
                "factor_title": localise(item["factor_title"]),
                "question": item["question"],
                "side": item["indicates"],
                "points": item["points"],
                "text": line,
            }
            for item, line in zip(items, rationale_lines(items), strict=True)
        ],
    }


def _differs(row: ClassificationAssessment) -> bool:
    return not (
        (row.determination == WorkerType.EMPLOYEE and row.suggestion == Suggestion.EMPLOYEE_LEANING)
        or (
            row.determination == WorkerType.CONTRACTOR
            and row.suggestion == Suggestion.CONTRACTOR_LEANING
        )
    )


def determination_body(row: ClassificationAssessment) -> dict[str, Any] | None:
    if row.status != AssessmentStatus.DETERMINED:
        return None
    return {
        "assessment": str(row.public_id),
        "determination": row.determination,
        "determination_label": str(WorkerType(row.determination).label),
        "treatment": row.treatment,
        "treatment_label": row.get_treatment_display(),
        "effective_from": row.effective_from,
        "previous_type": row.previous_type,
        "suggestion": row.suggestion,
        "suggestion_label": str(Suggestion(row.suggestion).label) if row.suggestion else "",
        "employee_points": row.employee_points,
        "contractor_points": row.contractor_points,
        "differs_from_suggestion": _differs(row),
        "reason": row.reason,
        "determined_by": _who(row.determined_by),
        "determined_at": row.determined_at,
        "factor_set": {"code": row.factor_set.code, "version": row.factor_set.version},
    }


def summary(row: ClassificationAssessment) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        "worker": {"id": str(row.worker.public_id), "name": row.worker.display_name},
        "status": row.status,
        "factor_set": {"code": row.factor_set.code, "version": row.factor_set.version},
        "suggestion": row.suggestion,
        "employee_points": row.employee_points,
        "contractor_points": row.contractor_points,
        "determination": row.determination,
        "treatment": row.treatment,
        "effective_from": row.effective_from,
        "created_at": row.created_at,
        "determined_at": row.determined_at,
    }


def detail(row: ClassificationAssessment) -> dict[str, Any]:
    from numo9.files.models import Attachment

    quebec = _quebec(row.worker)
    saved = service.answers(row)
    evidence_counts: dict[Any, int] = defaultdict(int)
    for public_id in Attachment.objects.filter(
        object_public_id__in=[a.public_id for a in saved],
        content_type__model="factoranswer",
        deleted_at__isnull=True,
        document__deleted_at__isnull=True,
    ).values_list("object_public_id", flat=True):
        evidence_counts[public_id] += 1
    progress = service.progress(row)
    result = suggest(row.factor_set, answers_of(row))
    return {
        **summary(row),
        "quebec": quebec,
        "questionnaire": questionnaire(row.factor_set, quebec),
        "answers": {
            a.question.code: {
                "id": str(a.public_id),
                "answer": a.answer,
                "note": a.note,
                "evidence": evidence_counts.get(a.public_id, 0),
            }
            for a in saved
        },
        "progress": {
            "answered": progress.answered,
            "total": progress.total,
            "complete": progress.complete,
            "factors": [
                {
                    "code": f.code,
                    "title": localise(f.title),
                    "answered": f.answered,
                    "total": f.total,
                }
                for f in progress.factors
            ],
        },
        "suggestion_now": suggestion_body(result),
        "determination_detail": determination_body(row),
        "guidance": guidance(quebec=quebec, factor_set=row.factor_set),
        "locked": row.locked,
    }


# ---- badges ------------------------------------------------------------------------------------


def badge(
    worker: Worker,
    rows: list[ClassificationAssessment],
    today: dt.date,
    current: ClassificationFactorSet | None,
) -> dict[str, Any] | None:
    """The worker's classification badge from their live assessments (module docstring)."""
    determined = sorted(
        (r for r in rows if r.status == AssessmentStatus.DETERMINED and r.effective_from),
        key=lambda r: r.effective_from or dt.date.min,
        reverse=True,
    )
    draft = next((r for r in rows if r.status == AssessmentStatus.DRAFT), None)
    in_force = next((r for r in determined if r.effective_from and r.effective_from <= today), None)
    body: dict[str, Any] = {
        "worker": str(worker.public_id),
        "name": worker.display_name,
        "type": worker.type,
        "draft": str(draft.public_id) if draft else None,
        "answered": 0,
        "total": 0,
        "determination": None,
        "effective_from": None,
        "upcoming": None,
    }
    if draft is not None:
        answered = FactorAnswer.objects.filter(assessment=draft, deleted_at__isnull=True).count()
        body["answered"] = answered
        body["total"] = draft.factor_set.questions().count()
    shown = in_force or (determined[-1] if determined else None)
    if shown is not None:
        body["determination"] = str(shown.public_id)
        body["effective_from"] = shown.effective_from
        future = [r for r in determined if r.effective_from and r.effective_from > today]
        if future:
            body["upcoming"] = {
                "determination": future[-1].determination,
                "effective_from": future[-1].effective_from,
            }
    if determined and (
        draft is not None or (current is not None and determined[0].factor_set_id != current.pk)
    ):
        state = "needs_review"
    elif in_force is not None:
        state = in_force.determination
    elif determined:
        state = determined[-1].previous_type or worker.type  # decided ahead: today's type
    elif draft is not None:
        state = "in_progress"
    elif worker.type == WorkerType.CONTRACTOR:
        state = "undecided"
    else:
        return None  # employees without an assessment: no badge
    body["state"] = state
    return body


def badges(today: dt.date | None = None) -> list[dict[str, Any]]:
    day = today or _today()
    grouped: dict[int, list[ClassificationAssessment]] = defaultdict(list)
    for row in ClassificationAssessment.objects.filter(deleted_at__isnull=True).select_related(
        "factor_set"
    ):
        grouped[row.worker_id].append(row)
    current = current_set(day=day)
    found = []
    for worker in Worker.objects.filter(deleted_at__isnull=True).order_by(
        "legal_last_name", "legal_first_name", "id"
    ):
        body = badge(worker, grouped.get(worker.pk, []), day, current)
        if body is not None:
            found.append(body)
    return found


# ---- input -------------------------------------------------------------------------------------


class StartInput(serializers.Serializer[Any]):
    worker = serializers.UUIDField()


class AnswerInput(serializers.Serializer[Any]):
    answer = serializers.ChoiceField(choices=Answer.choices)
    note = serializers.CharField(max_length=1000, allow_blank=True, required=False, default="")


class EvidenceInput(serializers.Serializer[Any]):
    document = serializers.UUIDField()


class DeterminationInput(serializers.Serializer[Any]):
    determination = serializers.ChoiceField(choices=WorkerType.choices)
    effective_from = serializers.DateField()
    reason = serializers.CharField(max_length=2000, allow_blank=True)


def _valid(serializer: type[serializers.Serializer[Any]], data: Any) -> dict[str, Any]:
    incoming = serializer(data=data)
    incoming.is_valid(raise_exception=True)
    return dict(incoming.validated_data)


def _conflict(code: str, detail_text: str) -> Response:
    return Response({"code": code, "detail": detail_text}, status=status.HTTP_409_CONFLICT)


def _answer_row(row: ClassificationAssessment, question: str) -> FactorAnswer:
    found: FactorAnswer | None = FactorAnswer.objects.filter(
        assessment=row, question__code=question, deleted_at__isnull=True
    ).first()
    if found is None:
        raise NotFound
    return found


# ---- views -------------------------------------------------------------------------------------


class ClassificationListView(APIView):
    queryset = ClassificationAssessment._base_manager.none()

    @requires_permission(CLASSIFICATION_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="people_classifications_list",
        parameters=[
            OpenApiParameter("worker", OpenApiTypes.UUID),
            OpenApiParameter("status", OpenApiTypes.STR),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = ClassificationAssessment.objects.filter(deleted_at__isnull=True).select_related(
            "worker", "factor_set"
        )
        worker = _worker_param(request, required=False)
        if worker is not None:
            rows = rows.filter(worker=worker)
        wanted = request.query_params.get("status")
        if wanted in AssessmentStatus.values:
            rows = rows.filter(status=wanted)
        return Response({"results": [summary(r) for r in rows.order_by("-created_at", "-id")]})

    @requires_permission(CLASSIFICATION_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_classifications_start",
        request=StartInput,
        responses={201: OpenApiTypes.OBJECT, 200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _valid(StartInput, request.data)
        worker = live_worker(data["worker"])
        existing = service.draft_of(worker)
        row = existing or _service(service.start_assessment, worker, user=request.user)
        code = status.HTTP_200_OK if existing else status.HTTP_201_CREATED
        return Response(detail(_assessment(row.public_id)), status=code)


class ClassificationGuidanceView(APIView):
    queryset = ClassificationAssessment._base_manager.none()

    @requires_permission(CLASSIFICATION_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="people_classifications_guidance",
        parameters=[OpenApiParameter("worker", OpenApiTypes.UUID)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        worker = _worker_param(request, required=False)
        quebec = _quebec(worker) if worker is not None else False
        factor_set = current_set()
        return Response(
            {
                "guidance": guidance(quebec=quebec, factor_set=factor_set),
                "questionnaire": questionnaire(factor_set, quebec) if factor_set else None,
                "quebec": quebec,
            }
        )


class ClassificationBadgesView(APIView):
    queryset = ClassificationAssessment._base_manager.none()

    @requires_permission(CLASSIFICATION_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="people_classifications_badges",
        parameters=[OpenApiParameter("state", OpenApiTypes.STR)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        every = badges()
        counts = dict.fromkeys(BADGE_STATES, 0)
        for body in every:
            counts[body["state"]] = counts.get(body["state"], 0) + 1
        wanted = [s for s in str(request.query_params.get("state", "")).split(",") if s]
        found = [b for b in every if b["state"] in wanted] if wanted else every
        return Response({"results": found, "counts": counts})


class ClassificationHistoryView(APIView):
    queryset = ClassificationAssessment._base_manager.none()

    @requires_permission(CLASSIFICATION_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="people_classifications_history",
        parameters=[OpenApiParameter("worker", OpenApiTypes.UUID, required=True)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        worker = _worker_param(request)
        if worker is None:  # pragma: no cover - _worker_param refuses a missing worker
            raise NotFound
        today = _today()
        rows = list(
            ClassificationAssessment.objects.filter(
                worker=worker, deleted_at__isnull=True
            ).select_related("factor_set", "determined_by")
        )
        treatment = service.payroll_treatment(worker, today)
        draft = service.draft_of(worker)
        return Response(
            {
                "worker": {
                    "id": str(worker.public_id),
                    "name": worker.display_name,
                    "type": worker.type,
                },
                "today": today,
                "type_today": service.type_on(worker, today),
                "treatment_today": {
                    "code": treatment.code,
                    "slip": treatment.slip,
                    "t4a_box": treatment.t4a_box,
                    "withhold_cpp_qpp": treatment.withhold_cpp_qpp,
                    "withhold_ei": treatment.withhold_ei,
                    "withhold_income_tax": treatment.withhold_income_tax,
                    "regular_run_allowed": treatment.regular_run_allowed,
                },
                "determinations": [determination_body(r) for r in service.determinations(worker)],
                "draft": None if draft is None else summary(draft),
                "badge": badge(worker, rows, today, current_set(day=today)),
                "guidance": guidance(quebec=_quebec(worker)),
            }
        )


class ClassificationDetailView(APIView):
    queryset = ClassificationAssessment._base_manager.none()

    @requires_permission(CLASSIFICATION_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="people_classification_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(detail(_assessment(public_id)))

    @requires_permission(CLASSIFICATION_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="people_classification_discard", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _assessment(public_id)
        if row.locked:
            return _conflict(
                "people.classification.assessment_locked",
                _("A determined assessment is kept: start a new assessment instead."),
            )
        with transaction.atomic():
            for answer in service.answers(row):
                answer.soft_delete()
            row.soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ClassificationAnswerView(APIView):
    queryset = ClassificationAssessment._base_manager.none()

    @requires_permission(CLASSIFICATION_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_classification_answer",
        request=AnswerInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any, public_id: Any, question: str) -> Response:
        row = _assessment(public_id)
        data = _valid(AnswerInput, request.data)
        _service(service.answer, row, question, data["answer"], data.get("note", ""))
        return Response(detail(_assessment(public_id)))

    @requires_permission(CLASSIFICATION_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_classification_answer_clear", responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request: Request, org: Any, public_id: Any, question: str) -> Response:
        row = _assessment(public_id)
        _service(service.clear_answer, row, question)
        return Response(detail(_assessment(public_id)))


class ClassificationEvidenceView(APIView):
    queryset = ClassificationAssessment._base_manager.none()

    @requires_permission(CLASSIFICATION_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="people_classification_evidence_list", responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request: Request, org: Any, public_id: Any, question: str) -> Response:
        from numo9.files.serializers import AttachmentSerializer

        answer = _answer_row(_assessment(public_id), question)
        links = service.evidence(answer)
        return Response({"results": AttachmentSerializer(links, many=True).data})

    @requires_permission(CLASSIFICATION_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_classification_evidence_attach",
        request=EvidenceInput,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any, question: str) -> Response:
        from numo9.files.api import get_document
        from numo9.files.serializers import AttachmentSerializer

        row = _assessment(public_id)
        answer = _answer_row(row, question)
        data = _valid(EvidenceInput, request.data)
        document = get_document(data["document"])
        link = _service(service.attach_evidence, answer, document, user=request.user)
        return Response(AttachmentSerializer(link).data, status=status.HTTP_201_CREATED)


class ClassificationSuggestionView(APIView):
    queryset = ClassificationAssessment._base_manager.none()

    @requires_permission(CLASSIFICATION_EDIT.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_classification_suggest", responses={200: OpenApiTypes.OBJECT}
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _assessment(public_id)
        _service(apply_suggestion, row)
        return Response(detail(_assessment(public_id)))


class ClassificationDeterminationView(APIView):
    queryset = ClassificationAssessment._base_manager.none()

    @requires_permission(CLASSIFICATION_DETERMINE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="people_classification_determine",
        request=DeterminationInput,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        row = _assessment(public_id)
        if row.locked:
            return _conflict(
                "people.classification.assessment_locked",
                _("This assessment is determined: start a new assessment to change answers."),
            )
        data = _valid(DeterminationInput, request.data)
        _service(
            service.determine,
            row,
            data["determination"],
            data["effective_from"],
            data["reason"],
            request.user,
            ip=client_ip(request),
        )
        return Response(detail(_assessment(public_id)))
