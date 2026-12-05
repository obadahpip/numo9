"""Adjusted trial balance and proposed adjustments API (K-10-T06), under ``/api/v1/o/<org>/``.

- ``GET reports/adjusted-tb`` — the adjusted trial balance (K-10-T03): ``date_from`` /
  ``date_to`` (default: this financial year), ``book`` = ``accounting`` (default) or ``tax``.
  Rows sorted by code with the account, opening / debits / credits / closing, adjustment debit /
  credit, adjusted (signed amounts, debit positive) and ``values`` — the ten debit/credit columns
  of the screen and the export — and the AJE chips (``adjustments``); ``totals`` (ten columns),
  ``balanced``, ``difference`` (Σ adjusted: 0.00 when every adjustment balances), the
  included adjustments, ``export_report`` (K-10-T08: the report slug whose
  ``reports/<slug>/export?file=pdf|xlsx|csv`` is this run as a file) and
  ``working_paper.available`` (an L-03 working-paper target is registered);
- ``GET reports/adjusted-tb/working-paper`` — ``available`` and the target's ``templates``;
  ``POST`` (``date_from``, ``date_to``, ``book``, ``template``) — Send to working paper (K-10-T08,
  ``numo9.adjustments.working_paper``): 201 with the working paper (id, name, url), 409
  ``adjustments.working_paper.unavailable`` until L-03 registers its target. Needs
  ``accounting.sheets.manage`` + feature ``accounting.sheets.write`` (it writes a working paper);
- ``GET reports/proposed-adjustments`` — the organisation's adjustments, newest number first
  (``status``: draft, posted, discarded — comma-separated; default all); ``POST`` a draft
  (``date``, ``description``, ``book``, ``journal_type``, ``lines``: ``account`` id, ``debit``,
  ``credit``, ``description``, ``tax_category`` key) → 201;
- ``GET`` / ``PUT`` / ``DELETE reports/proposed-adjustments/<id>`` — one adjustment / replace a
  draft / discard a draft (200 with the discarded adjustment);
- ``POST reports/proposed-adjustments/post`` ``{adjustments: [ids]}`` — Post selected
  (K-10-T05): per adjustment ``outcome`` posted / submitted (awaiting approval) / refused with
  its ``problems``.

Each adjustment carries ``state`` — draft, awaiting_approval (its journal waits for an approver),
posted, discarded — its journal (id, number, status) and, for a draft, ``problems`` (K-10-T04:
empty = ready to post). Reading needs ``reports.reports.view`` + feature
``accounting.reports.read``; writing, discarding and posting ``accounting.journals.post`` +
feature ``accounting.journals.write``. 409 ``adjustments.not_draft`` /
``adjustments.awaiting_approval`` for an adjustment that can't change; 400 for a bad body or
parameter. Another organisation's adjustment is a 404.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.ledger.models import Account, Book, JournalStatus, TaxAdjustmentCategory
from numo9.ledger.sequence import format_journal_number
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org
from numo9.tenancy.models import Organisation

from .adjusted_tb import AdjustedRow, AdjustedTrialBalance, adjusted_trial_balance
from .models import AdjustmentStatus, AdjustmentType, ProposedAdjustment
from .permissions import (
    JOURNALS_POST,
    READ_FEATURE,
    REPORTS_VIEW,
    SHEETS_MANAGE,
    SHEETS_WRITE_FEATURE,
    WRITE_FEATURE,
)
from .posting import AdjustmentRefused, post_selected
from .services import discard, save_adjustment
from .validation import problems

TB_BOOKS = (Book.ACCOUNTING, Book.TAX)
#: The registered report whose ``/export`` is this screen as PDF / XLSX / CSV (K-10-T08).
EXPORT_REPORT = "adjusted-trial-balance"


def _money(value: Decimal) -> str:
    return f"{value:.2f}"


def _user(request: Request) -> Any:
    return request.user if request.user.is_authenticated else None


def _refused(error: AdjustmentRefused) -> Response:
    return Response(
        {"code": error.code, "detail": " ".join(str(m) for m in error.messages)},
        status=status.HTTP_409_CONFLICT,
    )


def _org() -> Organisation:
    organisation = current_org()
    if organisation is None:  # the tenant middleware always sets it on these routes
        raise NotFound(_("There's no such organisation."))
    return organisation


def _bad(code: str, detail: str) -> Response:
    return Response({"code": code, "detail": detail}, status=status.HTTP_400_BAD_REQUEST)


# ---- bodies ------------------------------------------------------------------------------------


def state_of(adjustment: ProposedAdjustment) -> str:
    journal = adjustment.journal
    if (
        adjustment.status == AdjustmentStatus.DRAFT
        and journal is not None
        and journal.status == JournalStatus.AWAITING_APPROVAL
    ):
        return "awaiting_approval"
    return adjustment.status


def adjustment_body(adjustment: ProposedAdjustment) -> dict[str, Any]:
    lines: Any = adjustment.lines.order_by("line_no").select_related("account", "tax_category")
    lines = list(lines)
    debit = sum((line.debit for line in lines), Decimal("0.00"))
    credit = sum((line.credit for line in lines), Decimal("0.00"))
    journal = adjustment.journal
    state = state_of(adjustment)
    return {
        "id": str(adjustment.public_id),
        "number": adjustment.number,
        "label": adjustment.label,
        "date": adjustment.date.isoformat(),
        "description": adjustment.description,
        "book": adjustment.book,
        "journal_type": adjustment.journal_type,
        "status": adjustment.status,
        "state": state,
        "journal": None
        if journal is None
        else {
            "id": str(journal.public_id),
            "number": format_journal_number(adjustment.organisation, journal.number) or None,
            "status": journal.status,
        },
        "lines": [
            {
                "line_no": line.line_no,
                "account": {
                    "id": str(line.account.public_id),
                    "code": line.account.code,
                    "name": line.account.name,
                    "type": line.account.type,
                },
                "debit": _money(line.debit),
                "credit": _money(line.credit),
                "description": line.description,
                "tax_category": line.tax_category.key if line.tax_category else None,
            }
            for line in lines
        ],
        "total_debit": _money(debit),
        "total_credit": _money(credit),
        "problems": problems(adjustment) if state == AdjustmentStatus.DRAFT else [],
        "created_at": adjustment.created_at.isoformat() if adjustment.created_at else None,
        "posted_at": adjustment.posted_at.isoformat() if adjustment.posted_at else None,
    }


def row_body(row: AdjustedRow, public_ids: dict[int, str]) -> dict[str, Any]:
    return {
        "key": f"account:{row.code}",
        "account": {
            "id": public_ids.get(row.account_id, ""),
            "code": row.code,
            "name": row.name,
            "type": row.type,
        },
        "opening": _money(row.opening),
        "debit": _money(row.debit),
        "credit": _money(row.credit),
        "closing": _money(row.closing),
        "adjustment_debit": _money(row.adjustment_debit),
        "adjustment_credit": _money(row.adjustment_credit),
        "adjusted": _money(row.adjusted),
        "values": [_money(v) for v in row.values()],
        "adjustments": [
            {"id": ref.public_id, "number": ref.number, "label": ref.label}
            for ref in row.adjustments
        ],
    }


def adjusted_body(result: AdjustedTrialBalance) -> dict[str, Any]:
    public_ids = dict(
        Account.objects.filter(pk__in=[row.account_id for row in result.rows]).values_list(
            "pk", "public_id"
        )
    )
    ids = {pk: str(value) for pk, value in public_ids.items()}
    from .working_paper import available

    return {
        "book": result.book,
        "date_from": result.date_from.isoformat(),
        "date_to": result.date_to.isoformat(),
        "rows": [row_body(row, ids) for row in result.rows],
        "totals": [_money(v) for v in result.column_totals()],
        "balanced": result.balanced,
        "difference": _money(result.total_adjusted),
        "adjustments": [
            {"id": ref.public_id, "number": ref.number, "label": ref.label}
            for ref in result.adjustments
        ],
        "export_report": EXPORT_REPORT,
        "working_paper": {"available": available()},
    }


def default_period(organisation: Any, today: dt.date) -> tuple[dt.date, dt.date]:
    from numo9.orgsettings.service import get_settings
    from numo9.reports.parameters import resolve_range

    span = resolve_range("this_financial_year", today, get_settings(organisation))
    return span.start, span.end


def run_params(organisation: Any, query: Any) -> tuple[str, dt.date, dt.date]:
    """``book``, ``date_from``, ``date_to`` of a request (``ValueError`` naming the problem)."""
    book = query.get("book") or Book.ACCOUNTING
    if book not in TB_BOOKS:
        raise ValueError(_("book must be accounting or tax."))
    try:
        date_from = dt.date.fromisoformat(query["date_from"]) if query.get("date_from") else None
        date_to = dt.date.fromisoformat(query["date_to"]) if query.get("date_to") else None
    except ValueError:
        raise ValueError(_("date_from and date_to are dates (YYYY-MM-DD).")) from None
    if date_from is None or date_to is None:
        start, end = default_period(organisation, timezone.localdate())
        date_from, date_to = date_from or start, date_to or end
    if date_from > date_to:
        raise ValueError(_("date_from must be on or before date_to."))
    return book, date_from, date_to


# ---- input -------------------------------------------------------------------------------------


class LineInputSerializer(serializers.Serializer[Any]):
    account = serializers.UUIDField(help_text="The account's id")
    debit = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0"),
        required=False,
        default=Decimal("0"),
    )
    credit = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0"),
        required=False,
        default=Decimal("0"),
    )
    description = serializers.CharField(
        max_length=500, required=False, allow_blank=True, default=""
    )
    tax_category = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        default=None,
        help_text="Tax adjustment category key (K-07-T04) — on a tax adjustment's P&L lines",
    )


class AdjustmentInputSerializer(serializers.Serializer[Any]):
    date = serializers.DateField()
    description = serializers.CharField(
        max_length=500, required=False, allow_blank=True, default=""
    )
    book = serializers.ChoiceField(choices=Book.choices, required=False, default=Book.BOTH)
    journal_type = serializers.ChoiceField(
        choices=AdjustmentType.choices, required=False, default=AdjustmentType.ADJUSTING
    )
    lines = LineInputSerializer(many=True)


class PostSelectedSerializer(serializers.Serializer[Any]):
    adjustments = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=200)


def _resolved(data: dict[str, Any]) -> dict[str, Any]:
    """Accounts and categories by id / key, this organisation's only (400 on the line)."""
    lines = data["lines"]
    accounts = {
        a.public_id: a
        for a in Account.objects.filter(
            public_id__in={line["account"] for line in lines}, deleted_at__isnull=True
        )
    }
    keys = {line["tax_category"] for line in lines if line.get("tax_category")}
    categories = {c.key: c for c in TaxAdjustmentCategory.objects.filter(key__in=keys)}
    missing: dict[str, Any] = {}
    out = []
    for index, line in enumerate(lines):
        found: dict[str, list[str]] = {}
        if line["account"] not in accounts:
            found["account"] = [_("There's no account with this id in this organisation.")]
        key = line.get("tax_category") or None
        if key and key not in categories:
            found["tax_category"] = [
                _("There's no tax adjustment category %(key)s.") % {"key": key}
            ]
        if found:
            missing[str(index)] = found
            continue
        out.append(
            {
                **line,
                "account": accounts[line["account"]],
                "tax_category": categories.get(key) if key else None,
            }
        )
    if missing:
        raise serializers.ValidationError({"lines": missing})
    return {**data, "lines": out}


def _adjustment(public_id: Any) -> ProposedAdjustment:
    found: ProposedAdjustment | None = (
        ProposedAdjustment.objects.filter(public_id=public_id, deleted_at__isnull=True)
        .select_related("journal", "organisation")
        .first()
    )
    if found is None:
        raise NotFound(_("There's no such adjustment."))
    return found


# ---- views -------------------------------------------------------------------------------------


class AdjustedTrialBalanceView(APIView):
    @requires_permission(REPORTS_VIEW.key)
    @requires_feature(READ_FEATURE)
    @extend_schema(
        operation_id="reports_adjusted_tb",
        summary="Adjusted trial balance: TB + draft adjustments per account",
        parameters=[
            OpenApiParameter("date_from", str, description="ISO date; default: financial year"),
            OpenApiParameter("date_to", str, description="ISO date; default: financial year"),
            OpenApiParameter("book", str, enum=["accounting", "tax"]),
        ],
        responses={200: dict},
    )
    def get(self, request: Request, org: Any) -> Response:
        organisation = current_org()
        try:
            book, date_from, date_to = run_params(organisation, request.query_params)
        except ValueError as error:
            return _bad("reports.param.invalid", str(error))
        result = adjusted_trial_balance(book, date_from, date_to, organisation=organisation)
        return Response(adjusted_body(result))


class ProposedAdjustmentListView(APIView):
    queryset = ProposedAdjustment._base_manager.none()

    @requires_permission(REPORTS_VIEW.key)
    @requires_feature(READ_FEATURE)
    @extend_schema(
        operation_id="proposed_adjustments_list",
        summary="Proposed adjustments (AJE-1, AJE-2 …) with their state and problems",
        parameters=[OpenApiParameter("status", str, description="draft,posted,discarded")],
        responses={200: dict},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = ProposedAdjustment.objects.filter(deleted_at__isnull=True).select_related(
            "journal", "organisation"
        )
        wanted = [s for s in (request.query_params.get("status") or "").split(",") if s]
        unknown = sorted(set(wanted) - set(AdjustmentStatus.values))
        if unknown:
            return _bad("adjustments.status.invalid", _("status: draft, posted or discarded."))
        if wanted:
            rows = rows.filter(status__in=wanted)
        return Response({"results": [adjustment_body(a) for a in rows.order_by("-number")]})

    @requires_permission(JOURNALS_POST.key)
    @requires_feature(WRITE_FEATURE)
    @extend_schema(
        operation_id="proposed_adjustments_create",
        summary="Draft a proposed adjustment (numbered AJE-n)",
        request=AdjustmentInputSerializer,
        responses={201: dict},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = AdjustmentInputSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = _resolved(dict(incoming.validated_data))
        try:
            item = save_adjustment(_org(), data, user=_user(request))
        except AdjustmentRefused as error:
            return _refused(error)
        return Response(adjustment_body(item), status=status.HTTP_201_CREATED)


class ProposedAdjustmentDetailView(APIView):
    queryset = ProposedAdjustment._base_manager.none()

    @requires_permission(REPORTS_VIEW.key)
    @requires_feature(READ_FEATURE)
    @extend_schema(operation_id="proposed_adjustments_get", responses={200: dict})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(adjustment_body(_adjustment(public_id)))

    @requires_permission(JOURNALS_POST.key)
    @requires_feature(WRITE_FEATURE)
    @extend_schema(
        operation_id="proposed_adjustments_update",
        summary="Replace a draft adjustment's header and lines",
        request=AdjustmentInputSerializer,
        responses={200: dict},
    )
    def put(self, request: Request, org: Any, public_id: Any) -> Response:
        item = _adjustment(public_id)
        incoming = AdjustmentInputSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = _resolved(dict(incoming.validated_data))
        try:
            item = save_adjustment(_org(), data, adjustment=item, user=_user(request))
        except AdjustmentRefused as error:
            return _refused(error)
        return Response(adjustment_body(_adjustment(item.public_id)))

    @requires_permission(JOURNALS_POST.key)
    @requires_feature(WRITE_FEATURE)
    @extend_schema(
        operation_id="proposed_adjustments_discard",
        summary="Discard a draft adjustment (its number stays taken)",
        responses={200: dict},
    )
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        try:
            item = discard(_adjustment(public_id))
        except AdjustmentRefused as error:
            return _refused(error)
        return Response(adjustment_body(_adjustment(item.public_id)))


class ProposedAdjustmentPostView(APIView):
    @requires_permission(JOURNALS_POST.key)
    @requires_feature(WRITE_FEATURE)
    @extend_schema(
        operation_id="proposed_adjustments_post",
        summary="Post selected adjustments through the journal approval workflow",
        request=PostSelectedSerializer,
        responses={200: dict},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = PostSelectedSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        ids = set(incoming.validated_data["adjustments"])
        found = list(ProposedAdjustment.objects.filter(public_id__in=ids, deleted_at__isnull=True))
        if len(found) != len(ids):
            return _bad(
                "adjustments.unknown", _("One of the adjustments isn't in this organisation.")
            )
        outcomes = post_selected(found, user=_user(request))
        return Response(
            {
                "results": [
                    {
                        "adjustment": adjustment_body(_adjustment(o.adjustment.public_id)),
                        "outcome": o.outcome,
                        "problems": o.problems,
                    }
                    for o in outcomes
                ]
            }
        )


class WorkingPaperInputSerializer(serializers.Serializer[Any]):
    date_from = serializers.DateField(required=False, allow_null=True, default=None)
    date_to = serializers.DateField(required=False, allow_null=True, default=None)
    book = serializers.ChoiceField(
        choices=[(b, b) for b in TB_BOOKS], required=False, default=Book.ACCOUNTING
    )
    template = serializers.CharField(
        max_length=120, required=False, allow_blank=True, allow_null=True, default=None
    )


class WorkingPaperView(APIView):
    """Send to working paper (K-10-T08): the L-03 hook (``numo9.adjustments.working_paper``)."""

    @requires_permission(REPORTS_VIEW.key)
    @requires_feature(READ_FEATURE)
    @extend_schema(operation_id="reports_adjusted_tb_working_paper_options", responses={200: dict})
    def get(self, request: Request, org: Any) -> Response:
        from . import working_paper

        return Response(
            {
                "available": working_paper.available(),
                "templates": [
                    {"key": t.key, "name": t.name} for t in working_paper.templates(_org())
                ],
            }
        )

    @requires_permission(SHEETS_MANAGE.key)
    @requires_feature(SHEETS_WRITE_FEATURE)
    @extend_schema(
        operation_id="reports_adjusted_tb_working_paper",
        summary="Send the adjusted trial balance to a working paper (L-03 template)",
        request=WorkingPaperInputSerializer,
        responses={201: dict, 409: dict},
    )
    def post(self, request: Request, org: Any) -> Response:
        from numo9.reports.engine import ReportError, registry
        from numo9.reports.runner import report_body

        from . import working_paper

        incoming = WorkingPaperInputSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        organisation = _org()
        raw = {"book": data["book"]}
        for name in ("date_from", "date_to"):
            if data.get(name):
                raw[name] = data[name].isoformat()
        try:
            body = report_body(
                organisation, registry.get(EXPORT_REPORT), raw, today=timezone.localdate()
            )
        except ReportError as error:
            return _bad(error.code, str(error))
        params = body["params"]
        try:
            made = working_paper.send(
                working_paper.WorkingPaperRequest(
                    organisation=organisation,
                    user=_user(request),
                    book=params["book"],
                    date_from=dt.date.fromisoformat(params["date_from"]),
                    date_to=dt.date.fromisoformat(params["date_to"]),
                    template=data.get("template") or None,
                    body=body,
                )
            )
        except working_paper.WorkingPaperUnavailable as error:
            return Response(
                {"code": error.code, "detail": " ".join(error.messages)},
                status=status.HTTP_409_CONFLICT,
            )
        except DjangoValidationError as error:  # the target refused (e.g. an unknown template)
            codes = [e.code for errors in getattr(error, "error_dict", {}).values() for e in errors]
            code = error.code if getattr(error, "code", None) else None
            return _bad(code or (codes[0] if codes else "invalid"), " ".join(error.messages))
        return Response(
            {"id": made.id, "name": made.name, "url": made.url}, status=status.HTTP_201_CREATED
        )
