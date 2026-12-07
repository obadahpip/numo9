"""Attachments upload (W-01-T19, A-06): ``POST /attachments`` (multipart) — the file goes through
the documents service of the web app (``numo9.files.services``): name / type / size checks
(**25 MB** at most — 413 ``files.too_large`` before anything is stored), type sniffed from the
content (415 ``files.type_mismatch``), SHA-256 and duplicate linking, the virus scan queued
(status ``scanning``); with ``record_type`` + ``record_id`` it is attached to that record
(``numo9.files.attachments.attach``), else it lands in the documents inbox.

``record_type`` is one of ``invoice``, ``bill``, ``contact``, ``item``, ``bank_transaction``,
``journal``.
"""

from __future__ import annotations

from typing import Any

from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import requires_feature
from numo9.files import attachments, services
from numo9.files.api import storage_errors
from numo9.files.models import DocumentSource
from numo9.files.permissions import FILES_UPLOAD
from numo9.rbac.drf import requires_permission

from ..views import PublicAPIView

WRITE = "accounting.documents.write"
RECORD_TYPES = {
    "invoice": "sales.Invoice",
    "bill": "purchases.Bill",
    "contact": "contacts.Contact",
    "item": "items.Item",
    "bank_transaction": "banking.BankTransaction",
    "journal": "ledger.JournalEntry",
}


class AttachmentUploadSerializer(serializers.Serializer[Any]):
    file = serializers.FileField()
    record_type = serializers.ChoiceField(choices=sorted(RECORD_TYPES), required=False)
    record_id = serializers.UUIDField(required=False)


class AttachmentSerializer(serializers.Serializer[Any]):
    document_id = serializers.UUIDField()
    name = serializers.CharField()
    size = serializers.IntegerField()
    mime = serializers.CharField(allow_blank=True)
    sha256 = serializers.CharField(allow_blank=True)
    status = serializers.CharField(help_text="scanning until the virus scan has run")
    duplicate = serializers.BooleanField(help_text="The same file was already stored")
    record_type = serializers.CharField(allow_null=True)
    record_id = serializers.UUIDField(allow_null=True)


class AttachmentUpload(PublicAPIView):
    parser_classes = [MultiPartParser]
    required_scope = "files:write"

    @requires_permission(FILES_UPLOAD.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="attachments_upload",
        summary="Upload a file (≤ 25 MB), optionally attached to a record",
        request={"multipart/form-data": AttachmentUploadSerializer},
        responses={201: AttachmentSerializer},
        tags=["Files"],
    )
    def post(self, request: Request) -> Response:
        incoming = AttachmentUploadSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        upload = data["file"]
        record_type = data.get("record_type")
        if bool(record_type) != bool(data.get("record_id")):
            raise ValidationError(
                {"record_id": [_("Send record_type and record_id together, or neither.")]}
            )
        organisation = self.require_principal().organisation
        if record_type:  # the record must exist before the file is stored
            try:
                attachments.get_record(RECORD_TYPES[record_type], data["record_id"])
            except attachments.RecordNotFound:
                raise NotFound from None
        # Name, type and the 25 MB limit are checked before a byte is read or stored.
        services.check_name_and_size(upload.name, upload.size)
        started = timezone.now()
        with storage_errors():  # an object-storage outage is a 503, not a 500
            document = services.store_received(
                organisation, upload.name, upload.read(), source=DocumentSource.UPLOAD
            )
        duplicate = document.created_at < started  # the same file was already there
        if not duplicate and document.created_by_id is None:
            document.created_by = self.require_principal().user
            document.save(update_fields=["created_by", "updated_at"])
        if record_type:
            attachments.attach(
                document,
                RECORD_TYPES[record_type],
                data["record_id"],
                user=self.require_principal().user,
            )
        body = {
            "document_id": str(document.public_id),
            "name": document.name,
            "size": document.size,
            "mime": document.mime or "",
            "sha256": document.sha256 or "",
            "status": document.status,
            "duplicate": duplicate,
            "record_type": record_type,
            "record_id": str(data["record_id"]) if record_type else None,
        }
        return Response(body, status=201)
