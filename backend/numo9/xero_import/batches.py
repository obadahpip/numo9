"""Import batches (T-01-T04 / T08): start one, find the organisation's active one.

``start_batch(organisation, conversion_date, user=…)`` — a conversion import, or a **history**
import when the organisation already finalised one (phase plan rule: a finalised organisation
can't run a conversion import again). A second active batch is refused
(``xero_import.batch.exists``, naming the open one) before the database constraint would.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from .models import BatchKind, BatchStatus, ImportBatch


def active_batch() -> ImportBatch | None:
    found: ImportBatch | None = ImportBatch.objects.active().order_by("-created_at").first()
    return found


def start_batch(organisation: Any, conversion_date: dt.date, *, user: Any = None) -> ImportBatch:
    existing = active_batch()
    if existing is not None:
        raise ValidationError(
            _(
                "This organisation already has an import in progress (started %(date)s): "
                "continue it or undo it first."
            )
            % {"date": existing.created_at.date().isoformat()},
            code="xero_import.batch.exists",
            params={"batch": str(existing.public_id)},
        )
    finalised = ImportBatch.objects.filter(
        status=BatchStatus.FINALISED, kind=BatchKind.CONVERSION, deleted_at__isnull=True
    ).exists()
    batch: ImportBatch = ImportBatch.objects.create(
        organisation=organisation,
        conversion_date=conversion_date,
        kind=BatchKind.HISTORY if finalised else BatchKind.CONVERSION,
        created_by=user if getattr(user, "pk", None) else None,
    )
    return batch
