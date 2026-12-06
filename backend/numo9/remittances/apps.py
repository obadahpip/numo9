from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class RemittancesConfig(AppConfig):
    """Source-deduction remittances (N-07, People: Payroll — Canada).

    N-07-T02 adds the organisation's remitter profile per RP program account
    (``RemitterProfile``: remitter type and effective dates), T03 the CRA remitting periods and
    due-date rules as platform data (``RemittanceRule``), T04 the period / due-date generator,
    T05 the ``Remittance`` and its aggregation from posted pay runs (refreshed when a run is
    posted, paid, voided or reversed), T07 the PD7A-style summary, T08 the status machine, the
    hourly job and the 7 / 3 / 1-day reminders, T09 / T10 payments (the G-09 hook and the manual
    record), T11 the deadline feed (outbox event, O-04 hooks, K-05 / V-04 provider)."""

    name = "numo9.remittances"
    label = "remittances"
    verbose_name = _("Remittances")

    def ready(self) -> None:
        from django.db.models.signals import post_save

        from numo9.payroll.models import PayRun

        from .aggregation import on_run_saved

        # A run's remittance follows its posting, payment, void and reversal (N-07-T05).
        post_save.connect(on_run_saved, sender=PayRun, dispatch_uid="remittances_run_saved")

        # The status follows every recalculation; reminder notification events (N-07-T08).
        from . import aggregation, status

        if status.after_refresh not in aggregation.AFTER_REFRESH:
            aggregation.AFTER_REFRESH.append(status.after_refresh)

        # Deadline feed (N-07-T11): an event per change for O-04, the K-05 / V-04 widget rows.
        from numo9.dashboard.deadlines import register_provider

        from . import events

        if events.on_refresh not in aggregation.AFTER_REFRESH:
            aggregation.AFTER_REFRESH.append(events.on_refresh)
        if events.on_status not in status.STATUS_HOOKS:
            status.STATUS_HOOKS.append(events.on_status)
        register_provider("payroll_remittances", events.remittance_deadlines)
