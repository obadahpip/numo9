"""Transmitter settings service (N-08-T04): the organisation's row, or an unsaved one prefilled
from the organisation settings (legal name, telephone, email) until it is saved."""

from __future__ import annotations

from typing import Any

from django.db import transaction

from numo9.orgsettings.service import get_settings

from .models import NAME_MAX, TransmitterSettings

FIELDS: tuple[str, ...] = (
    "transmitter_number",
    "transmitter_type",
    "transmitter_name",
    "language",
    "contact_name",
    "contact_phone",
    "contact_extension",
    "contact_email",
    "contact_email_2",
)


def transmitter_for(organisation: Any) -> TransmitterSettings:
    found: TransmitterSettings | None = TransmitterSettings.objects.filter(
        deleted_at__isnull=True
    ).first()
    if found is not None:
        return found
    settings = get_settings(organisation)
    name = (settings.legal_name or settings.display_name or organisation.name or "")[:NAME_MAX]
    return TransmitterSettings(
        organisation=organisation,
        transmitter_name=name,
        contact_phone=settings.phone or "",
        contact_email=(settings.email or "")[:60],
    )


@transaction.atomic
def save_transmitter(
    organisation: Any, values: dict[str, Any], user: Any = None
) -> TransmitterSettings:
    """Apply ``values`` (only the known fields) and save; ``YearendError`` lists every refusal."""
    row = transmitter_for(organisation)
    for name in FIELDS:
        if name in values:
            setattr(row, name, "" if values[name] is None else str(values[name]))
    if row.pk is None and user is not None and getattr(user, "is_authenticated", False):
        row.created_by = user
    row.save()
    return row
