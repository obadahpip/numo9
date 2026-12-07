"""``POST /exports/ledger``, ``GET /exports/ledger/{id}``, ``GET /exports/download/{token}`` —
the full-ledger export (W-01-T20; see ``numo9.public_api.exports``)."""

from __future__ import annotations

from typing import Any

from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import CORE, requires_feature
from numo9.entitlements.drf import allowed_when_read_only
from numo9.rbac.drf import PUBLIC, requires_permission

from .. import exports
from ..errors import problem_response
from ..models import ExportFormat, ExportStatus, LedgerExport
from ..views import PublicAPIView
from .base import money, one

READ, VIEW = "accounting.journals.read", "accounting.journals.view"


class LedgerExportInSerializer(serializers.Serializer[Any]):
    book = serializers.ChoiceField(
        choices=[("accounting", "accounting"), ("tax", "tax")], default="accounting"
    )
    date_from = serializers.DateField(required=False, allow_null=True, default=None)
    date_to = serializers.DateField(required=False, allow_null=True, default=None)
    format = serializers.ChoiceField(choices=ExportFormat.choices, default=ExportFormat.JSONL)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if (
            attrs.get("date_from")
            and attrs.get("date_to")
            and attrs["date_from"] > attrs["date_to"]
        ):
            raise serializers.ValidationError({"date_to": [_("The end date is before the start.")]})
        return attrs


class LedgerExportSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    status = serializers.ChoiceField(choices=ExportStatus.choices)
    book = serializers.CharField()
    date_from = serializers.DateField(allow_null=True)
    date_to = serializers.DateField()
    format = serializers.ChoiceField(choices=ExportFormat.choices)
    rows = serializers.IntegerField()
    total_debit = serializers.CharField()
    total_credit = serializers.CharField()
    sha256 = serializers.CharField(allow_blank=True)
    download_url = serializers.CharField(allow_null=True, help_text="Signed, valid 24 hours")
    expires_at = serializers.DateTimeField(allow_null=True)
    created_at = serializers.DateTimeField()


def export_body(export: LedgerExport) -> dict[str, Any]:
    ready = export.status == ExportStatus.READY and (
        export.expires_at is None or export.expires_at > timezone.now()
    )
    return {
        "id": str(export.public_id),
        "status": export.status,
        "book": export.book,
        "date_from": export.date_from.isoformat() if export.date_from else None,
        "date_to": export.date_to.isoformat(),
        "format": export.format,
        "rows": export.rows,
        "total_debit": money(export.total_debit),
        "total_credit": money(export.total_credit),
        "sha256": export.sha256,
        "download_url": f"/api/public/v1/exports/download/{exports.download_token(export)}"
        if ready
        else None,
        "expires_at": export.expires_at.isoformat() if export.expires_at else None,
        "created_at": export.created_at.isoformat(),
    }


class LedgerExportCreate(PublicAPIView):
    queryset = LedgerExport._base_manager.none()
    required_scope = "accounting:read"

    @requires_permission(VIEW)
    @requires_feature(READ)
    @allowed_when_read_only  # a read-only organisation takes its data with it (U-03-T08)
    @extend_schema(
        operation_id="ledger_exports_create",
        summary="Start a full-ledger export (JSON Lines or CSV, by book and dates)",
        request=LedgerExportInSerializer,
        responses={202: LedgerExportSerializer},
        tags=["Exports"],
    )
    def post(self, request: Request) -> Response:
        incoming = LedgerExportInSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        principal = self.require_principal()
        export = exports.start(
            principal.organisation,
            book=data["book"],
            date_from=data.get("date_from"),
            date_to=data.get("date_to") or timezone.localdate(),
            fmt=data["format"],
            credential_id=principal.id,
            user=principal.user,
        )
        response = Response(export_body(export), status=202)
        response["Location"] = f"/api/public/v1/exports/ledger/{export.public_id}"
        return response


class LedgerExportDetail(PublicAPIView):
    queryset = LedgerExport._base_manager.none()
    required_scope = "accounting:read"

    @requires_permission(VIEW)
    @requires_feature(READ)
    @extend_schema(
        operation_id="ledger_exports_get",
        summary="An export's status and, once ready, its download URL (24 hours)",
        responses={200: LedgerExportSerializer},
        tags=["Exports"],
    )
    def get(self, request: Request, public_id: Any) -> Response:
        return Response(export_body(one(LedgerExport.objects.all(), public_id)))


class LedgerExportDownload(PublicAPIView):
    """The signed URL: the token names the export and its organisation and expires 24 hours
    after it was issued (no other credential)."""

    required_permission = PUBLIC
    required_feature = CORE

    @extend_schema(exclude=True)
    def get(self, request: Request, token: str) -> Any:
        from numo9.files import storage
        from numo9.tenancy.context import org_context
        from numo9.tenancy.models import Organisation

        value = exports.read_token(token)
        if value is None:
            return problem_response(
                410,
                "public_api.download_expired",
                _("This download link has expired or isn't valid. Start a new export."),
                request,
            )
        organisation = Organisation.objects.filter(public_id=str(value.get("o"))).first()
        if organisation is None:
            raise NotFound
        with org_context(organisation):
            export = LedgerExport.objects.filter(public_id=str(value.get("e"))).first()
            if export is None:
                raise NotFound
            if export.status != ExportStatus.READY or (
                export.expires_at is not None and export.expires_at <= timezone.now()
            ):
                return problem_response(
                    410,
                    "public_api.download_expired",
                    _("This download link has expired or isn't valid. Start a new export."),
                    request,
                )
            data = storage.open_object(export.file_key).read()
        name = f"ledger-{export.book}-{export.date_to}.{export.format}"
        response = HttpResponse(data, content_type=exports.MIME[ExportFormat(export.format)])
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        response["Digest"] = f"sha-256={export.sha256}"
        return response
