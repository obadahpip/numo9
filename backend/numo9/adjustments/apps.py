from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class AdjustmentsConfig(AppConfig):
    """Proposed adjustments and the adjusted trial balance (K-10, gap #57): accountants draft
    adjusting journal entries (AJE-1, AJE-2 …) beside the trial balance, see the adjusted balance
    per account, and post the selected ones through the C-02/C-04 journal workflow."""

    name = "numo9.adjustments"
    label = "adjustments"
    verbose_name = _("Proposed adjustments")

    def ready(self) -> None:
        from numo9.ledger.services import POSTED_HOOKS
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        from . import report  # noqa: F401  # K-10-T08: the report (export) registers itself
        from .posting import mark_posted

        # K-10-T05: an adjustment's journal posted (at once or on approval) → the adjustment is
        # Posted, in the posting's transaction.
        if mark_posted not in POSTED_HOOKS:
            POSTED_HOOKS.append(mark_posted)

        SWEEP_FACTORIES["adjustments.ProposedAdjustment"] = _sweep_adjustment


def _sweep_adjustment(organisation: Any) -> Any:
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .models import ProposedAdjustment

    with org_context(organisation):
        return ProposedAdjustment.objects.create(
            organisation=organisation,
            number=ProposedAdjustment.next_number(organisation),
            date=dt.date(2026, 12, 31),
            description="Sweep",
        )
