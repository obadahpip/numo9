"""Budgets API (K-04-T05), under ``/api/v1/o/<org>/``.

- ``budgets`` — ``GET`` the list (``fiscal_year``, ``status`` — comma-separated; default every
  status but archived), each budget with its total; ``POST`` a budget (``name``, ``fiscal_year``,
  ``version``, ``book``, ``notes``; ``copy_from`` — a budget id whose amounts it starts with);
- ``budgets/<id>`` — ``GET``, ``PATCH`` (``name``, ``notes``, ``version`` / ``book`` while a draft,
  ``status``: approve, reopen, archive), ``DELETE`` (soft; an approved budget is archived first —
  409 ``budgets.budget.approved``);
- ``budgets/<id>/grid`` — ``GET`` the grid (months, rows of account × project with an amount per
  month and the row total, month totals per revenue / expenses / net); ``PUT`` ``{rows: [{account,
  project, amounts}]}`` replaces it (``services.save_grid``): 400 ``budgets.grid.invalid`` with
  every ``problems`` entry (row, field, code, message), nothing written; 409 on a budget that isn't
  a draft (``budgets.budget.locked``);
- ``budgets/<id>/fill`` — ``POST`` ``{helper, rows: [{account, project, amounts}], percent,
  total}``: the proposed amounts per row (``fill.fill``) — a preview, nothing saved;
- ``budgets/<id>/export`` — ``GET`` the XLSX file (``xlsx.export_budget``);
- ``budgets/<id>/import`` — ``POST`` multipart ``file`` (CSV/XLSX) and ``apply`` (default: dry
  run): rows, lines, total and every problem with its file row; ``apply`` replaces the grid;
- ``budgets/<id>/lines`` — ``GET`` ``account`` (code or id), ``from`` / ``to``, ``project`` (code
  or id; ``none`` = lines without one): the budget lines behind a Budget vs actual figure with
  ``total`` = the figure (K-04-T07 drill-down).

Feature keys ``accounting.budgets.read`` / ``.write`` (part of Accounting: a package without it
gets the 402 naming Accounting). Permissions ``accounting.budgets.view`` / ``.manage``. Another
organisation's budget is a 404.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, Sum
from django.http import HttpResponse
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .fill import RowKey, fill
from .models import (
    Budget,
    BudgetBook,
    BudgetError,
    BudgetLine,
    BudgetStatus,
    BudgetVersion,
)
from .permissions import BUDGETS_MANAGE, BUDGETS_VIEW
from .services import (
    Grid,
    GridError,
    copy_lines,
    find_account,
    find_project,
    read_grid,
    save_grid,
    set_status,
)

READ = "accounting.budgets.read"
WRITE = "accounting.budgets.write"
ZERO = Decimal("0.00")
MAX_IMPORT_BYTES = 5 * 1024 * 1024


def _money(value: Any) -> str:
    return f"{Decimal(value):.2f}"


def _budget(public_id: Any) -> Budget:
    found: Budget | None = Budget.objects.filter(
        public_id=public_id, deleted_at__isnull=True
    ).first()
    if found is None:
        raise NotFound(_("There's no such budget."))
    return found


def _refused(error: DjangoValidationError) -> Response:
    if isinstance(error, GridError):
        return Response(
            {
                "code": "budgets.grid.invalid",
                "detail": _("Some rows can't be saved; nothing was changed."),
                "problems": error.problems,
            },
            status=status.HTTP_400_BAD_REQUEST,
        )
    codes = [item.code for items in getattr(error, "error_dict", {}).values() for item in items]
    if "budgets.budget.locked" in codes:
        return Response(
            {"code": "budgets.budget.locked", "detail": " ".join(error.messages)},
            status=status.HTTP_409_CONFLICT,
        )
    raise drf_errors(error)


def budget_body(budget: Budget, total: Decimal | None = None) -> dict[str, Any]:
    if total is None:
        total = BudgetLine.objects.filter(budget=budget).aggregate(t=Sum("amount"))["t"] or ZERO
    return {
        "id": str(budget.public_id),
        "name": budget.name,
        "fiscal_year": budget.fiscal_year,
        "version": budget.version,
        "version_label": str(BudgetVersion(budget.version).label),
        "book": budget.book,
        "book_label": str(BudgetBook(budget.book).label),
        "status": budget.status,
        "status_label": str(BudgetStatus(budget.status).label),
        "editable": budget.editable,
        "start_date": budget.start_date,
        "end_date": budget.end_date,
        "months": [m.isoformat() for m in budget.months],
        "notes": budget.notes,
        "total": _money(total),
        "url": f"/o/{budget.organisation.public_id}/accounting/budgets/{budget.public_id}",
        "updated_at": budget.updated_at,
    }


def grid_body(budget: Budget, grid: Grid) -> dict[str, Any]:
    width = len(grid.months)
    sums = {kind: [ZERO] * width for kind in ("revenue", "expense")}
    rows = []
    for row in grid.rows:
        side = sums["revenue" if row.account.type == "revenue" else "expense"]
        for i, amount in enumerate(row.amounts):
            side[i] += amount
        rows.append(
            {
                "account": {
                    "id": str(row.account.public_id),
                    "code": row.account.code,
                    "name": row.account.name,
                    "type": row.account.type,
                },
                "project": None
                if row.project is None
                else {
                    "id": str(row.project.public_id),
                    "code": row.project.code,
                    "name": row.project.name,
                },
                "amounts": [_money(a) for a in row.amounts],
                "total": _money(row.total),
            }
        )
    net = [r - e for r, e in zip(sums["revenue"], sums["expense"], strict=True)]
    return {
        "budget": budget_body(budget),
        "months": [m.isoformat() for m in grid.months],
        "rows": rows,
        "totals": {
            "revenue": [_money(v) for v in sums["revenue"]],
            "expenses": [_money(v) for v in sums["expense"]],
            "net": [_money(v) for v in net],
            "revenue_total": _money(sum(sums["revenue"], ZERO)),
            "expenses_total": _money(sum(sums["expense"], ZERO)),
            "net_total": _money(sum(net, ZERO)),
        },
    }


class BudgetSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    fiscal_year = serializers.IntegerField(min_value=1900, max_value=2999, required=False)
    version = serializers.ChoiceField(choices=BudgetVersion.choices, required=False)
    book = serializers.ChoiceField(choices=BudgetBook.choices, required=False)
    status = serializers.ChoiceField(choices=BudgetStatus.choices, required=False)
    notes = serializers.CharField(required=False, allow_blank=True)
    copy_from = serializers.UUIDField(required=False, allow_null=True)


class GridRowSerializer(serializers.Serializer[Any]):
    account = serializers.CharField(allow_blank=True)
    project = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    amounts = serializers.ListField(
        child=serializers.CharField(allow_blank=True, allow_null=True), max_length=13
    )


class GridSerializer(serializers.Serializer[Any]):
    rows = GridRowSerializer(many=True)


class FillSerializer(serializers.Serializer[Any]):
    helper = serializers.ChoiceField(
        choices=("copy_actuals", "percent", "spread_even", "spread_seasonal")
    )
    rows = GridRowSerializer(many=True)
    percent = serializers.DecimalField(
        max_digits=7, decimal_places=2, required=False, allow_null=True
    )
    total = serializers.DecimalField(
        max_digits=18, decimal_places=2, required=False, allow_null=True
    )


def _valid(serializer: type[serializers.Serializer[Any]], data: Any, partial: bool = False) -> Any:
    incoming = serializer(data=data, partial=partial)
    incoming.is_valid(raise_exception=True)
    return dict(incoming.validated_data)


LIST_PARAMETERS = [
    OpenApiParameter("fiscal_year", OpenApiTypes.INT),
    OpenApiParameter("status", OpenApiTypes.STR, description="Statuses, comma-separated"),
]


class BudgetListView(APIView):
    queryset = Budget._base_manager.none()

    @requires_permission(BUDGETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="budgets_list",
        parameters=LIST_PARAMETERS,
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        params = request.query_params
        rows = Budget.objects.filter(deleted_at__isnull=True).select_related("organisation")
        statuses = [s for s in (params.get("status") or "").split(",") if s]
        if any(s not in BudgetStatus.values for s in statuses):
            raise ValidationError({"status": [_("Unknown status.")]})
        rows = (
            rows.filter(status__in=statuses)
            if statuses
            else rows.exclude(status=BudgetStatus.ARCHIVED)
        )
        if year := params.get("fiscal_year"):
            if not str(year).isdigit():
                raise ValidationError({"fiscal_year": [_("Use a year like 2026.")]})
            rows = rows.filter(fiscal_year=int(year))
        budgets = list(rows.annotate(n=Count("lines")).order_by("-fiscal_year", "name"))
        totals = dict(
            BudgetLine.objects.filter(budget__in=budgets)
            .values("budget_id")
            .annotate(t=Sum("amount"))
            .values_list("budget_id", "t")
        )
        return Response(
            {
                "results": [budget_body(b, totals.get(b.pk, ZERO)) for b in budgets],
                "count": len(budgets),
            }
        )

    @requires_permission(BUDGETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="budgets_create",
        request=BudgetSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        data = _valid(BudgetSerializer, request.data)
        if "fiscal_year" not in data:
            raise ValidationError({"fiscal_year": [_("Choose the fiscal year.")]})
        source = _budget(data["copy_from"]) if data.get("copy_from") else None
        person = request.user if request.user.is_authenticated else None
        budget = Budget(
            organisation=current_org(),
            created_by=person,
            name=data.get("name", ""),
            fiscal_year=data["fiscal_year"],
            version=data.get("version", BudgetVersion.ORIGINAL),
            book=data.get("book", source.book if source else BudgetBook.ACCOUNTING),
            notes=data.get("notes", ""),
        )
        try:
            with transaction.atomic():
                budget.save()
                if source is not None:
                    copy_lines(source, budget)
        except DjangoValidationError as error:
            return _refused(error)
        return Response(budget_body(budget), status=201)


class BudgetDetailView(APIView):
    queryset = Budget._base_manager.none()

    @requires_permission(BUDGETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="budgets_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(budget_body(_budget(public_id)))

    @requires_permission(BUDGETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="budgets_update",
        request=BudgetSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        budget = _budget(public_id)
        data = _valid(BudgetSerializer, request.data, partial=True)
        try:
            with transaction.atomic():
                for name in ("name", "notes"):
                    if name in data:
                        setattr(budget, name, data[name])
                for name in ("version", "book", "fiscal_year"):
                    if name in data and data[name] != getattr(budget, name):
                        if not budget.editable:
                            raise BudgetError.on(
                                name,
                                _("Set the budget back to draft to change its %(field)s.")
                                % {"field": name.replace("_", " ")},
                                "budgets.budget.locked_field",
                            )
                        if name == "fiscal_year" and budget.lines.exists():
                            raise BudgetError.on(
                                name,
                                _("A budget with amounts keeps its fiscal year."),
                                "budgets.budget.fiscal_year_in_use",
                            )
                        setattr(budget, name, data[name])
                        if name == "fiscal_year":
                            budget.start_date = budget.end_date = None  # type: ignore[assignment]
                budget.save()
                if "status" in data:
                    set_status(budget, data["status"])
        except DjangoValidationError as error:
            return _refused(error)
        return Response(budget_body(budget))

    @requires_permission(BUDGETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="budgets_delete", responses={204: None, 409: OpenApiTypes.OBJECT})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        budget = _budget(public_id)
        if budget.status == BudgetStatus.APPROVED:
            return Response(
                {
                    "code": "budgets.budget.approved",
                    "detail": _(
                        "%(budget)s is approved. Archive it, or set it back to draft, first."
                    )
                    % {"budget": budget.name},
                },
                status=status.HTTP_409_CONFLICT,
            )
        budget.soft_delete()
        return Response(status=204)


class BudgetGridView(APIView):
    queryset = Budget._base_manager.none()

    @requires_permission(BUDGETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="budgets_grid", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        budget = _budget(public_id)
        return Response(grid_body(budget, read_grid(budget)))

    @requires_permission(BUDGETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="budgets_grid_save",
        request=GridSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any, public_id: Any) -> Response:
        budget = _budget(public_id)
        data = _valid(GridSerializer, request.data)
        person = request.user if request.user.is_authenticated else None
        try:
            grid = save_grid(budget, [dict(r) for r in data["rows"]], actor=person)
        except DjangoValidationError as error:
            return _refused(error)
        return Response(grid_body(budget, grid))


class BudgetFillView(APIView):
    queryset = Budget._base_manager.none()

    @requires_permission(BUDGETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="budgets_fill",
        summary="Preview a fill helper on grid rows (nothing is saved)",
        request=FillSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        budget = _budget(public_id)
        data = _valid(FillSerializer, request.data)
        rows, problems = [], []
        for number, raw in enumerate(data["rows"], start=1):
            account = find_account(raw.get("account"))
            project = find_project(raw.get("project")) if raw.get("project") else None
            if account is None or (raw.get("project") and project is None):
                problems.append(number)
                continue
            rows.append(
                {
                    "key": RowKey(account.pk, project.pk if project else None),
                    "amounts": raw.get("amounts"),
                    "account": account,
                    "project": project,
                }
            )
        if problems:
            raise ValidationError(
                {"rows": [_("Rows %(rows)s name no account or project.") % {"rows": problems}]}
            )
        try:
            proposed = fill(
                budget,
                data["helper"],
                rows,
                percent=data.get("percent"),
                total=data.get("total"),
            )
        except DjangoValidationError as error:
            return _refused(error)
        except ArithmeticError:
            raise ValidationError({"rows": [_("An amount isn't a number.")]}) from None
        return Response(
            {
                "helper": data["helper"],
                "rows": [
                    {
                        "account": row["account"].code,
                        "project": row["project"].code if row["project"] else None,
                        "amounts": [_money(a) for a in out["amounts"]],
                        "total": _money(sum(out["amounts"], ZERO)),
                    }
                    for row, out in zip(rows, proposed, strict=True)
                ],
            }
        )


class BudgetExportView(APIView):
    queryset = Budget._base_manager.none()

    @requires_permission(BUDGETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="budgets_export",
        responses={(200, "application/octet-stream"): OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> HttpResponse:
        from .xlsx import export_budget

        content, content_type, name = export_budget(_budget(public_id))
        response = HttpResponse(content, content_type=content_type)
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response


class BudgetImportView(APIView):
    queryset = Budget._base_manager.none()
    parser_classes = [MultiPartParser]

    @requires_permission(BUDGETS_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="budgets_import",
        summary="Import a budget grid from CSV/XLSX: dry run (default) or apply",
        request={"multipart/form-data": OpenApiTypes.OBJECT},
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .xlsx import import_budget

        budget = _budget(public_id)
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"file": [_("Choose a CSV or Excel file.")]})
        if upload.size and upload.size > MAX_IMPORT_BYTES:
            raise ValidationError({"file": [_("A budget file is 5 MB at most.")]})
        form: Any = request.data
        apply = str(form.get("apply", "")).lower() in ("1", "true", "yes")
        if apply and not budget.editable:
            return _refused(
                BudgetError.on(
                    "budget",
                    _("%(budget)s isn't a draft, so it can't be imported into.")
                    % {"budget": budget.name},
                    "budgets.budget.locked",
                )
            )
        person = request.user if request.user.is_authenticated else None
        try:
            result = import_budget(
                budget,
                upload.read(),
                upload.name or "budget.xlsx",
                dry_run=not apply,
                actor=person,
            )
        except DjangoValidationError as error:
            if hasattr(error, "error_dict"):
                return _refused(error)
            raise ValidationError({"file": list(error.messages)}) from None
        return Response(result.as_dict())


def _date(params: Any, name: str) -> dt.date | None:
    raw = params.get(name)
    if not raw:
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError:
        raise ValidationError({name: [_("Use a date like 2026-03-31.")]}) from None


class BudgetLinesView(APIView):
    queryset = Budget._base_manager.none()

    @requires_permission(BUDGETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="budgets_lines",
        summary="The budget lines behind a Budget vs actual figure",
        parameters=[
            OpenApiParameter("account", OpenApiTypes.STR, required=True),
            OpenApiParameter("from", OpenApiTypes.DATE),
            OpenApiParameter("to", OpenApiTypes.DATE),
            OpenApiParameter("project", OpenApiTypes.STR),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        budget = _budget(public_id)
        params = request.query_params
        account = find_account(params.get("account"))
        if account is None:
            raise ValidationError({"account": [_("There's no such account.")]})
        lines = BudgetLine.objects.filter(budget=budget, account=account).select_related("project")
        start, end = _date(params, "from"), _date(params, "to")
        if start is not None:
            lines = lines.filter(period__gte=start.replace(day=1))
        if end is not None:
            lines = lines.filter(period__lte=end)
        ref = params.get("project")
        if ref == "none":
            lines = lines.filter(project__isnull=True)
        elif ref:
            project = find_project(ref)
            if project is None:
                raise ValidationError({"project": [_("There's no such project.")]})
            lines = lines.filter(project=project)
        found = list(lines.order_by("period", "project__code"))
        return Response(
            {
                "budget": {"id": str(budget.public_id), "name": budget.name},
                "account": {
                    "id": str(account.public_id),
                    "code": account.code,
                    "name": account.name,
                },
                "total": _money(sum((x.amount for x in found), ZERO)),
                "count": len(found),
                "lines": [
                    {
                        "month": x.period.isoformat(),
                        "project": None
                        if x.project is None
                        else {"code": x.project.code, "name": x.project.name},
                        "amount": _money(x.amount),
                    }
                    for x in found
                ],
                "grid_url": f"/o/{budget.organisation.public_id}/accounting/budgets/"
                f"{budget.public_id}",
            }
        )
