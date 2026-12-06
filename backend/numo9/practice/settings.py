"""The practice's own settings (O-01-T02): ``settings_for(practice)``, its billing organisation."""

from __future__ import annotations

from numo9.tenancy.context import practice_context
from numo9.tenancy.models import Organisation, Practice

from .models import PracticeSettings


def settings_for(practice: Practice) -> PracticeSettings:
    """The practice's settings row (created empty on first use)."""
    found: PracticeSettings | None = PracticeSettings.objects.for_practice(practice).first()
    if found is not None:
        return found
    row = PracticeSettings(practice=practice)
    row.save()
    return row


def billing_organisation(practice: Practice) -> Organisation | None:
    """The organisation whose books are the practice's own, or None when not set up."""
    row = PracticeSettings.objects.for_practice(practice).select_related("billing_organisation")
    found = row.first()
    return found.billing_organisation if found is not None else None


def set_billing_organisation(
    practice: Practice, organisation: Organisation | None
) -> PracticeSettings:
    row = settings_for(practice)
    row.billing_organisation = organisation
    with practice_context(practice):  # unique / constraint validation reads the scoped manager
        row.full_clean(exclude=["practice", "created_by"])
        row.save()
    return row
