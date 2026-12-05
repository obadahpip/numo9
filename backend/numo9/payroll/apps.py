from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PayrollConfig(AppConfig):
    """Payroll — Canada (Component N). N-12 adds the CRA payroll tables as versioned data: the
        edition template, ``PayrollEdition`` and its figures, the upload parser and validators, the
        activation service and the edition resolver (ADR-0015). N-02 adds pay schedules and pay
    runs: the state machine, population, approval, GL mapping, posting and reversal."""

    name = "numo9.payroll"
    label = "payroll"
    verbose_name = _("Payroll")

    def ready(self) -> None:
        from django.db.models.signals import post_delete, post_save

        from . import notifications  # noqa: F401  (pay-run approval events, N-02-T08)
        from .models import PayrollEdition
        from .resolver import on_edition_change

        # The pay-date → edition cache is versioned; any edition change invalidates it (N-12-T09).
        post_save.connect(
            on_edition_change, sender=PayrollEdition, dispatch_uid="payroll_edition_cache"
        )
        post_delete.connect(
            on_edition_change, sender=PayrollEdition, dispatch_uid="payroll_edition_cache_del"
        )

        # Built constants are dropped when an edition is activated (N-01-T05).
        from .activation import edition_activated
        from .constants import on_edition_activated

        edition_activated.connect(on_edition_activated, dispatch_uid="payroll_constants_cache")
