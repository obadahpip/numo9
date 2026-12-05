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
