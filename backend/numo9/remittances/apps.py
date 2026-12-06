from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class RemittancesConfig(AppConfig):
    """Source-deduction remittances (N-07, People: Payroll — Canada).

    N-07-T02 adds the organisation's remitter profile per RP program account
    (``RemitterProfile``: remitter type and effective dates), T03 the CRA remitting periods and
    due-date rules as platform data (``RemittanceRule``), T04 the period / due-date generator,
    T05 the ``Remittance`` and its aggregation from posted pay runs (refreshed when a run is
    posted, paid, voided or reversed)."""

    name = "numo9.remittances"
    label = "remittances"
    verbose_name = _("Remittances")

    def ready(self) -> None:
        from django.db.models.signals import post_save

        from numo9.payroll.models import PayRun

        from .aggregation import on_run_saved

        # A run's remittance follows its posting, payment, void and reversal (N-07-T05).
        post_save.connect(on_run_saved, sender=PayRun, dispatch_uid="remittances_run_saved")
