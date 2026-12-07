"""External references (T-01-T06): find and record which Numo9 record a source ID became.

- ``find(external_type, external_id)`` → the ``ExternalRef`` or ``None``;
- ``target_of(model, external_type, external_id)`` → the record itself (``None`` when there is no
  link or the record is gone);
- ``link(record, external_type, external_id, batch=…)`` records the link; linking the same source
  ID to the same record again is a no-op, to **another** record is refused
  (``xero_import.ref.conflict``) — a source ID is one record, always;
- ``refs_of(record)`` → the links pointing at a record.

IDs are compared as given except for surrounding spaces and case (Xero GUIDs are case-insensitive).
"""

from __future__ import annotations

from typing import Any

from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext as _

from numo9.tenancy.context import TenantContextMissing, current_org

from .models import ExternalRef, ImportBatch, ImportSource


def normalise_id(external_id: str) -> str:
    return (external_id or "").strip().lower()


def find(
    external_type: str, external_id: str, *, source: str = ImportSource.XERO
) -> ExternalRef | None:
    found: ExternalRef | None = ExternalRef.objects.filter(
        source=source, external_type=external_type, external_id=normalise_id(external_id)
    ).first()
    return found


def target_of[M: models.Model](
    model: type[M], external_type: str, external_id: str, *, source: str = ImportSource.XERO
) -> M | None:
    ref = find(external_type, external_id, source=source)
    if ref is None or ref.target_ct != ContentType.objects.get_for_model(model):
        return None
    return model._default_manager.filter(public_id=ref.target_id).first()


def link(
    record: Any,
    external_type: str,
    external_id: str,
    *,
    batch: ImportBatch | None = None,
    source: str = ImportSource.XERO,
) -> ExternalRef:
    organisation = current_org()
    if organisation is None:
        raise TenantContextMissing("External references need an active organisation.")
    key = normalise_id(external_id)
    target_ct = ContentType.objects.get_for_model(type(record))
    target_id = str(record.public_id)
    existing = find(external_type, key, source=source)
    if existing is not None:
        if (existing.target_ct_id, existing.target_id) == (target_ct.pk, target_id):
            return existing
        raise ValidationError(
            _("%(type)s %(id)s is already imported as another record.")
            % {"type": external_type, "id": external_id},
            code="xero_import.ref.conflict",
        )
    ref: ExternalRef = ExternalRef.objects.create(
        organisation=organisation,
        source=source,
        external_type=external_type,
        external_id=key,
        target_ct=target_ct,
        target_id=target_id,
        batch=batch,
    )
    return ref


def refs_of(record: Any) -> list[ExternalRef]:
    return list(
        ExternalRef.objects.filter(
            target_ct=ContentType.objects.get_for_model(type(record)),
            target_id=str(record.public_id),
        )
    )
