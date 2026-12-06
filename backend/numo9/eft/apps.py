from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class EFTConfig(AppConfig):
    """Electronic funds transfer files (N-06) — a shared service.

    The Payments Canada Standard 005 ("CPA 005") builder and validator, the organisation's EFT
    originators (``EFTOriginator``: the settings the bank gives with its EFT service, encrypted)
    and their file creation number sequence. Payroll direct deposit (N-06) and supplier payment
    batches (E-06) write their files through ``numo9.eft.service``. See docs/payments/cpa005.md."""

    name = "numo9.eft"
    label = "eft"
    verbose_name = _("EFT files")

    def ready(self) -> None:
        # EFT events in the audit viewer (N-06-T08): labels and ?scope=eft.
        from numo9.audit.presenter import ACTION_LABELS
        from numo9.audit.query import register_scope

        from .audit import ACTIONS, SCOPE_TYPES

        ACTION_LABELS.update(ACTIONS)
        register_scope("eft", SCOPE_TYPES)

        from numo9.tenancy.sweep import SWEEP_FACTORIES

        SWEEP_FACTORIES["eft.EFTOriginator"] = _sweep_originator

        # File creation numbers: skip those E-06 batches sent under the same originator ID from
        # the same bank account (N-06-T11).
        from .sequence import USED_NUMBER_SOURCES
        from .service import e06_numbers

        if e06_numbers not in USED_NUMBER_SOURCES:
            USED_NUMBER_SOURCES.append(e06_numbers)


def _sweep_originator(organisation: Any) -> Any:
    """A payroll originator for the tenant sweep (N-06-T09)."""
    import uuid

    from .originators import save_originator

    return save_originator(
        organisation,
        {
            "name": f"Sweep payroll {uuid.uuid4().hex[:8]}",
            "institution": "003",
            "originator_id": "SWEEP00001",
            "data_centre": "00310",
            "short_name": "SWEEP",
            "long_name": "Sweep Ltd.",
            "return_institution": "003",
            "return_transit": "01234",
            "return_account": "5550001",
        },
    )
