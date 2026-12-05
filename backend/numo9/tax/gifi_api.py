"""GIFI & T2 export API (G-07-T08), under ``/api/v1/o/<org>/tax/gifi/``.

- ``GET tax/gifi/mappings`` ``?date=&unmapped=1`` — every account (archived ones only with a
  tax-book figure) with its mapping in force on ``date`` (default: the last fiscal year end):
  GIFI code and description, ``source`` (mapping / account / inherited / none), the dated
  mapping's ``effective_from``, the account it is inherited from, the auto-suggestion (T03) for
  an unmapped account, its tax-book figure for the year (``amount``, debit − credit) and whether
  it blocks the export; ``unmapped_count`` (active accounts without a mapping — the badge) and
  ``blocker_count``;
- ``POST tax/gifi/mappings`` ``{effective_from: date | null, items: [{account, gifi}]}`` — map
  many accounts (bulk map / accept suggestions / drag onto a code): each item succeeds or fails on
  its own (``results`` with ``{account, ok, gifi | error: {code, detail}}``); without
  ``effective_from`` the account's base mapping changes, with it a dated mapping (T02); answers
  the new ``unmapped_count``;
- ``GET tax/gifi/codes`` ``?q=&type=`` — the GIFI tree for the right pane: assignable codes (by
  number or words of the description, those that fit ``type``) grouped by schedule and section;
- ``GET tax/gifi/suggest`` ``?name=&subtype=`` — suggestions for an account being created;
- ``GET tax/gifi/export`` ``?year_end=`` — the export preview: year, ``ready`` and ``checks``,
  ``blockers``, the Schedule 100 and 125 lines (with their accounts), the tie-out to the tax-book
  trial balance, the trial balance totals and the Schedule 141 block;
- ``GET tax/gifi/export/csv`` / ``tax/gifi/export/gfi`` ``?year_end=`` — the files (T07); **409**
  ``{code: tax.gifi.blocked, detail, blockers}`` while something blocks the export or it doesn't
  balance;
- ``GET / PUT tax/gifi/schedule-141`` ``?year_end=`` — the Schedule 141 answers (T06).

Features ``tax.gifi.read`` / ``tax.gifi.write`` (402 naming Tax without them); permissions
``tax.gifi.view`` to read and download, ``tax.gifi.map`` to map accounts and save Schedule 141.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.ledger.models import (
    SUBTYPE_TYPE,
    TYPE_GIFI_SECTIONS,
    Account,
    AccountType,
    GifiCode,
    GifiSection,
)
from numo9.ledger.period_close import fiscal_year_of
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org as _current_org
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .gifi_export import GifiExport, GifiLine, build
from .gifi_figures import figures
from .gifi_mapping import NONE, Blocker, blockers, resolve, set_mapping, unmapped
from .gifi_models import AccountingStandard, EngagementType
from .gifi_suggest import Suggestion, suggest, suggest_for_account
from .gifi_writers import CSV_TYPE, GFI_TYPE, filename, render_csv, render_gfi
from .permissions import GIFI_MAP, GIFI_VIEW
from .schedule141 import FLAGS, Schedule141Block, block, rows, save

READ = "tax.gifi.read"
WRITE = "tax.gifi.write"


def current_org() -> Organisation:
    organisation = _current_org()
    if organisation is None:
        raise NotFound()
    return organisation


def money(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.2f}"


def default_year_end(organisation: Organisation) -> dt.date:
    """The end of the last fiscal year that has ended (today's year if it ends today)."""
    today = timezone.localdate()
    with org_context(organisation):
        start, end = fiscal_year_of(organisation, today)
    return end if end <= today else start - dt.timedelta(days=1)


def date_param(request: Request, name: str, organisation: Organisation) -> dt.date:
    value = request.query_params.get(name)
    if not value:
        return default_year_end(organisation)
    try:
        return dt.date.fromisoformat(value)
    except ValueError as error:
        raise ValidationError(
            {name: [serializers.ErrorDetail(_("Enter a date as YYYY-MM-DD."), code="invalid")]}
        ) from error


def suggestion_json(item: Suggestion | None) -> dict[str, str] | None:
    if item is None:
        return None
    return {"code": item.code, "description": item.description, "rule": item.rule}


def blocker_json(item: Blocker) -> dict[str, Any]:
    return {
        "account": str(item.account.public_id),
        "code": item.account.code,
        "name": item.account.name,
        "reason": item.reason,
        "gifi": item.gifi,
        "amount": money(item.amount),
        "detail": item.detail,
    }


# ---- mappings ---------------------------------------------------------------------------------


class MappingItemSerializer(serializers.Serializer[Any]):
    account = serializers.UUIDField()
    gifi = serializers.CharField(max_length=4)


class MappingBulkSerializer(serializers.Serializer[Any]):
    effective_from = serializers.DateField(required=False, allow_null=True)
    items = serializers.ListField(child=MappingItemSerializer(), allow_empty=False, max_length=500)


def mappings_json(organisation: Organisation, on: dt.date, only_unmapped: bool) -> dict[str, Any]:
    resolved = resolve(organisation, on)
    data = figures(organisation, on)
    blocked = {item.account.pk for item in blockers(organisation, on)}
    codes = {row.code: row for row in GifiCode.objects.all()}
    accounts = Account._base_manager.filter(
        organisation=organisation, deleted_at__isnull=True
    ).order_by("code")
    by_pk = {account.pk: account for account in accounts}
    items = []
    unmapped_count = 0
    for account in accounts:
        amount = data.amount(account.pk)
        if account.status != "active" and not amount:
            continue
        found = resolved.get(account.pk, NONE)
        if found.code is None and account.status == "active":
            unmapped_count += 1
        if only_unmapped and found.code is not None:
            continue
        gifi = codes.get(found.code or "")
        parent = by_pk.get(found.from_account_id or 0)
        first = suggest_for_account(account)[:1] if found.code is None else []
        items.append(
            {
                "id": str(account.public_id),
                "code": account.code,
                "name": account.name,
                "type": account.type,
                "subtype": account.subtype,
                "status": account.status,
                "parent": str(by_pk[account.parent_id].public_id)
                if account.parent_id in by_pk
                else None,
                "gifi": {"code": gifi.code, "description": gifi.description} if gifi else None,
                "source": found.source,
                "effective_from": found.effective_from,
                "inherited_from": {"id": str(parent.public_id), "code": parent.code}
                if parent is not None
                else None,
                "suggestion": suggestion_json(first[0] if first else None),
                "amount": money(amount),
                "blocks_export": account.pk in blocked,
            }
        )
    return {
        "date": on,
        "unmapped_count": unmapped_count,
        "blocker_count": len(blocked),
        "accounts": items,
    }


class GifiMappingListView(APIView):
    @extend_schema(
        operation_id="tax_gifi_mappings",
        summary="Accounts with their GIFI mapping on a date, suggestions and the unmapped count",
        parameters=[
            OpenApiParameter("date", OpenApiTypes.DATE),
            OpenApiParameter("unmapped", OpenApiTypes.BOOL),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    @requires_permission(GIFI_VIEW.key)
    @requires_feature(READ)
    def get(self, request: Request, org: Any) -> Response:
        organisation = current_org()
        on = date_param(request, "date", organisation)
        only = request.query_params.get("unmapped") in ("1", "true")
        return Response(mappings_json(organisation, on, only))

    @extend_schema(
        operation_id="tax_gifi_mappings_map",
        summary="Map many accounts to GIFI codes (each succeeds or fails on its own)",
        request=MappingBulkSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    @requires_permission(GIFI_MAP.key)
    @requires_feature(WRITE)
    def post(self, request: Request, org: Any) -> Response:
        organisation = current_org()
        body = MappingBulkSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        effective_from = body.validated_data.get("effective_from")
        items = body.validated_data["items"]
        with org_context(organisation):
            accounts = {
                account.public_id: account
                for account in Account.objects.filter(
                    public_id__in=[item["account"] for item in items]
                )
            }
        results = []
        for item in items:
            account = accounts.get(item["account"])
            if account is None:
                results.append(
                    {
                        "account": str(item["account"]),
                        "ok": False,
                        "error": {
                            "code": "tax.gifi.account_unknown",
                            "detail": _("No such account."),
                        },
                    }
                )
                continue
            try:
                found = set_mapping(account, item["gifi"], effective_from, actor=request.user)
            except DjangoValidationError as error:  # GIFI rules (T04) or the chart's (C-01)
                results.append(
                    {
                        "account": str(account.public_id),
                        "ok": False,
                        "error": {"code": error.code or "", "detail": error.messages[0]},
                    }
                )
                continue
            results.append(
                {
                    "account": str(account.public_id),
                    "ok": True,
                    "gifi": found.code,
                    "effective_from": found.effective_from,
                }
            )
        on = effective_from or default_year_end(organisation)
        return Response(
            {"results": results, "unmapped_count": len(unmapped(organisation, on))},
            status=status.HTTP_200_OK,
        )


# ---- codes and suggestions --------------------------------------------------------------------


class GifiCodeTreeView(APIView):
    @extend_schema(
        operation_id="tax_gifi_codes",
        summary="Assignable GIFI codes grouped by schedule and section (the mapper's tree)",
        parameters=[
            OpenApiParameter("q", OpenApiTypes.STR),
            OpenApiParameter("type", OpenApiTypes.STR),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    @requires_permission(GIFI_VIEW.key)
    @requires_feature(READ)
    def get(self, request: Request, org: Any) -> Response:
        current_org()
        query = GifiCode.objects.filter(is_summary=False, retired_in="")
        account_type = request.query_params.get("type") or ""
        if account_type:
            if account_type not in AccountType.values:
                raise ValidationError({"type": [_("Unknown account type.")]})
            query = query.filter(section__in=TYPE_GIFI_SECTIONS[account_type])
        text = (request.query_params.get("q") or "").strip()
        if text.isdigit():
            query = query.filter(code__startswith=text)
        elif text:
            for word in text.split():
                query = query.filter(description__icontains=word)
        groups: dict[tuple[int, str], list[dict[str, str]]] = {}
        for row in query.order_by("code"):
            groups.setdefault((row.schedule, row.section), []).append(
                {"code": row.code, "description": row.description}
            )
        return Response(
            {
                "sections": [
                    {
                        "schedule": schedule,
                        "section": section,
                        "label": str(GifiSection(section).label),
                        "codes": codes,
                    }
                    for (schedule, section), codes in groups.items()
                ]
            }
        )


class GifiSuggestView(APIView):
    @extend_schema(
        operation_id="tax_gifi_suggest",
        summary="GIFI suggestions for an account name and sub-type",
        parameters=[
            OpenApiParameter("name", OpenApiTypes.STR),
            OpenApiParameter("subtype", OpenApiTypes.STR),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    @requires_permission(GIFI_VIEW.key)
    @requires_feature(READ)
    def get(self, request: Request, org: Any) -> Response:
        current_org()
        subtype = request.query_params.get("subtype") or ""
        if subtype not in SUBTYPE_TYPE:
            raise ValidationError({"subtype": [_("Unknown account sub-type.")]})
        found = suggest(request.query_params.get("name") or "", subtype)
        return Response({"suggestions": [suggestion_json(item) for item in found]})


# ---- export -----------------------------------------------------------------------------------


def line_json(line: GifiLine) -> dict[str, Any]:
    return {
        "code": line.code,
        "description": line.description,
        "amount": money(line.amount),
        "total": line.is_total,
        "accounts": [
            {"id": a.public_id, "code": a.code, "name": a.name, "amount": money(a.amount)}
            for a in line.accounts
        ],
    }


def schedule141_json(data: Schedule141Block) -> dict[str, Any]:
    return {
        "year_end": data.year_end,
        "saved": data.saved,
        "practice": data.practice,
        "values": data.values,
        "rows": [
            {"part": part, "key": key, "question": question, "answer": answer}
            for part, key, question, answer in rows(data)
        ],
    }


def export_json(export: GifiExport) -> dict[str, Any]:
    tb = export.tax_trial_balance
    return {
        "year": {"start": export.start, "end": export.end},
        "ready": export.ready,
        "checks": export.checks,
        "blockers": [blocker_json(item) for item in export.blockers],
        "schedules": {
            "100": [line_json(line) for line in export.schedule(100)],
            "125": [line_json(line) for line in export.schedule(125)],
        },
        "tie_out": [
            {
                "key": row.key,
                "label": row.label,
                "tax_book": money(row.tax_book),
                "export": money(row.export),
                "difference": money(row.difference),
            }
            for row in export.tie_out
        ],
        "tax_trial_balance": {
            "as_of": tb.as_of,
            "total_debit": money(tb.total_debit),
            "total_credit": money(tb.total_credit),
            "balanced": tb.balanced,
        },
        "schedule_141": schedule141_json(block(export.organisation, export.end)),
    }


class GifiExportView(APIView):
    @extend_schema(
        operation_id="tax_gifi_export_preview",
        summary="The GIFI export preview: Schedules 100 / 125, blockers, tie-out, Schedule 141",
        parameters=[OpenApiParameter("year_end", OpenApiTypes.DATE)],
        responses={200: OpenApiTypes.OBJECT},
    )
    @requires_permission(GIFI_VIEW.key)
    @requires_feature(READ)
    def get(self, request: Request, org: Any) -> Response:
        organisation = current_org()
        export = build(organisation, date_param(request, "year_end", organisation))
        return Response(export_json(export))


def blocked(export: GifiExport) -> Response:
    return Response(
        {
            "code": "tax.gifi.blocked",
            "detail": _(
                "Map every account with a tax-book balance and make the balance sheet balance "
                "before you export."
            ),
            "blockers": [blocker_json(item) for item in export.blockers],
            "checks": export.checks,
        },
        status=status.HTTP_409_CONFLICT,
    )


class GifiExportFileView(APIView):
    file_format = "csv"

    @extend_schema(
        operation_id="tax_gifi_export_file",
        summary="Download the GIFI export (CSV or GIFI flat file); 409 while blocked",
        parameters=[OpenApiParameter("year_end", OpenApiTypes.DATE)],
        responses={
            (200, "application/octet-stream"): OpenApiTypes.BINARY,
            409: OpenApiTypes.OBJECT,
        },
    )
    @requires_permission(GIFI_VIEW.key)
    @requires_feature(READ)
    def get(self, request: Request, org: Any) -> Response | HttpResponse:
        organisation = current_org()
        year_end = date_param(request, "year_end", organisation)
        if self.file_format == "gfi":
            export = build(organisation, year_end, whole_dollars=True)
            if not export.ready:
                return blocked(export)
            content, content_type = render_gfi(export), GFI_TYPE
        else:
            export = build(organisation, year_end)
            if not export.ready:
                return blocked(export)
            content, content_type = render_csv(export, block(organisation, year_end)), CSV_TYPE
        response = HttpResponse(content, content_type=content_type)
        name = filename(export, self.file_format)
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response


class GifiExportCsvView(GifiExportFileView):
    file_format = "csv"


class GifiExportGfiView(GifiExportFileView):
    file_format = "gfi"


# ---- Schedule 141 -----------------------------------------------------------------------------


class Schedule141Serializer(serializers.Serializer[Any]):
    engagement_type = serializers.ChoiceField(choices=EngagementType.choices, required=False)
    prepared_by_practice = serializers.BooleanField(required=False)
    accountant_name = serializers.CharField(max_length=200, allow_blank=True, required=False)
    accounting_standard = serializers.ChoiceField(
        choices=AccountingStandard.choices, required=False
    )

    def get_fields(self) -> dict[str, Any]:
        fields = super().get_fields()
        for name in FLAGS:
            fields[name] = serializers.BooleanField(required=False)
        return fields


class Schedule141View(APIView):
    @extend_schema(
        operation_id="tax_gifi_schedule141",
        summary="The Schedule 141 answers of a tax year (defaults until saved)",
        parameters=[OpenApiParameter("year_end", OpenApiTypes.DATE)],
        responses={200: OpenApiTypes.OBJECT},
    )
    @requires_permission(GIFI_VIEW.key)
    @requires_feature(READ)
    def get(self, request: Request, org: Any) -> Response:
        organisation = current_org()
        year_end = date_param(request, "year_end", organisation)
        return Response(schedule141_json(block(organisation, year_end)))

    @extend_schema(
        operation_id="tax_gifi_schedule141_save",
        summary="Save the Schedule 141 answers of a tax year",
        parameters=[OpenApiParameter("year_end", OpenApiTypes.DATE)],
        request=Schedule141Serializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    @requires_permission(GIFI_MAP.key)
    @requires_feature(WRITE)
    def put(self, request: Request, org: Any) -> Response:
        organisation = current_org()
        year_end = date_param(request, "year_end", organisation)
        body = Schedule141Serializer(data=request.data)
        body.is_valid(raise_exception=True)
        saved = save(organisation, year_end, dict(body.validated_data), request.user)
        return Response(schedule141_json(saved))
