"""KPI thresholds (H-13-T08): an organisation's target and alert level per KPI.

``set_threshold(organisation, definition, target, alert, user)`` creates or changes the live
threshold — refusals ``ThresholdInvalid(field, message)``: both numbers required (at most four
decimals, at most 14 digits before the point); for a higher-is-better KPI the alert level must be
**below** the target, for a lower-is-better KPI **above** it. ``remove_threshold`` soft-deletes it.
Both are audited by the model (``kpis.kpithreshold.*``).
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import KpiDefinition, KpiThreshold

LIMIT = Decimal("1e14")


class ThresholdInvalid(ValueError):
    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field
        self.message = message


def _number(value: Any, field: str) -> Decimal:
    try:
        number = Decimal(str(value).strip().replace(",", ""))
    except (InvalidOperation, ValueError):
        raise ThresholdInvalid(field, _("Enter a number.")) from None
    if not number.is_finite() or abs(number) >= LIMIT:
        raise ThresholdInvalid(field, _("Enter a number."))
    if number != number.quantize(Decimal("0.0001")):
        raise ThresholdInvalid(field, _("Use at most four decimals."))
    return number


def set_threshold(
    organisation: Any, definition: KpiDefinition, target: Any, alert: Any, user: Any = None
) -> KpiThreshold:
    if target in (None, ""):
        raise ThresholdInvalid("target", _("Enter the target."))
    if alert in (None, ""):
        raise ThresholdInvalid("alert", _("Enter the alert level."))
    goal, warn = _number(target, "target"), _number(alert, "alert")
    if definition.higher_is_better and warn >= goal:
        raise ThresholdInvalid(
            "alert", _("The alert level must be below the target when higher is better.")
        )
    if not definition.higher_is_better and warn <= goal:
        raise ThresholdInvalid(
            "alert", _("The alert level must be above the target when lower is better.")
        )
    with org_context(organisation), transaction.atomic():
        row = (
            KpiThreshold.objects.select_for_update()
            .filter(kpi=definition, deleted_at__isnull=True)
            .order_by("pk")
            .first()
        )
        if row is None:
            row = KpiThreshold(
                organisation=organisation,
                kpi=definition,
                created_by=user if getattr(user, "is_authenticated", False) else None,
            )
        row.target, row.alert = goal, warn
        row.save()
        return row


def remove_threshold(organisation: Any, definition: KpiDefinition) -> bool:
    with org_context(organisation), transaction.atomic():
        row = KpiThreshold.objects.filter(kpi=definition, deleted_at__isnull=True).first()
        if row is None:
            return False
        row.soft_delete()
        return True
