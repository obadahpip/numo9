"""Document requests (O-03): the request service.

- ``link_document(item, document, user=…)`` (O-03-T03) — attach an A-06 document of the requested
  organisation to an item: a new version on the item (the earlier file is kept, ``replaced_at``),
  and the request's period / tax year copied onto the document (gap 32: requested documents land
  tagged) with the tags ``document-request`` and the request number. A document of another
  organisation is refused (``practice.request.foreign_document``); the same document twice on one
  item is returned as it is (``duplicate``).
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.files.models import TAGS_PER_DOCUMENT, Document, normalise_tags

from .models import DocumentRequestItem, DocumentRequestUpload

REQUEST_TAG = "document-request"


def _refuse(message: str, code: str, field: str = "non_field_errors") -> ValidationError:
    return ValidationError({field: [ValidationError(message, code=code)]})


def tag_document(document: Document, item: DocumentRequestItem) -> None:
    """The request's period and tax year onto the document, plus its request tags."""
    request = item.request
    changed: list[str] = []
    if request.period and document.period != request.period:
        document.period = request.period
        changed.append("period")
    if request.tax_year and document.tax_year != request.tax_year:
        document.tax_year = request.tax_year
        changed.append("tax_year")
    tags = normalise_tags([*document.tags, REQUEST_TAG, request.number])[:TAGS_PER_DOCUMENT]
    if tags != list(document.tags):
        document.tags = tags
        changed.append("tags")
    if changed:
        document.save(update_fields=[*changed, "updated_at"])


def current_upload(item: DocumentRequestItem) -> DocumentRequestUpload | None:
    """The item's latest file (not replaced), if any."""
    found: DocumentRequestUpload | None = (
        DocumentRequestUpload._base_manager.filter(item=item, replaced_at__isnull=True)
        .select_related("document", "uploaded_by")
        .order_by("-version")
        .first()
    )
    return found


def link_document(
    item: DocumentRequestItem, document: Document, *, user: Any = None, duplicate: bool = False
) -> tuple[DocumentRequestUpload, bool]:
    """Attach ``document`` to ``item`` as its newest version. Returns ``(upload, created)`` —
    ``created`` is False when the document already was on the item (nothing changes)."""
    request = item.request
    if document.organisation_id != request.organisation_id:
        raise _refuse(
            _("This file belongs to another organisation."),
            "practice.request.foreign_document",
            "document",
        )
    with transaction.atomic():
        DocumentRequestItem._base_manager.select_for_update().filter(pk=item.pk).first()
        uploads = DocumentRequestUpload._base_manager.filter(item=item)
        existing = uploads.filter(document=document).first()
        if existing is not None:
            return existing, False
        latest = uploads.order_by("-version").first()
        for previous in uploads.filter(replaced_at__isnull=True):
            previous.replaced_at = timezone.now()
            previous.save(update_fields=["replaced_at", "updated_at"])
        upload = DocumentRequestUpload(
            practice_id=item.practice_id,
            item=item,
            document=document,
            uploaded_by=user if getattr(user, "is_authenticated", False) else None,
            version=(latest.version + 1) if latest else 1,
            duplicate=duplicate,
            created_by=user if getattr(user, "is_authenticated", False) else None,
        )
        upload.save()
        tag_document(document, item)
    return upload, True
