from typing import Any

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
    record), T11 the deadline feed (outbox event, O-04 hooks, K-05 / V-04 provider), T12 the
    API, T14 the audit viewer labels."""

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

        # Audit viewer labels and ?scope=remittances (N-07-T14).
        from numo9.audit.presenter import ACTION_LABELS
        from numo9.audit.query import register_scope

        from .audit import ACTIONS, SCOPE_TYPES

        ACTION_LABELS.update(ACTIONS)
        register_scope("remittances", SCOPE_TYPES)

        # Tenant sweep (N-07-T12): a remittance (and its profile) for the API routes.
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        SWEEP_FACTORIES["remittances.Remittance"] = _sweep_remittance
        SWEEP_FACTORIES["remittances.RemitterProfile"] = _sweep_profile

        # T4 Summary line 82 "remittances made" (N-08-T08 seam of numo9.yearend).
        from numo9.yearend.summaries import REMITTANCE_PROVIDERS

        from .summary import remitted_for_year

        REMITTANCE_PROVIDERS.setdefault("t4", remitted_for_year)


def _sweep_profile(organisation: Any) -> Any:
    """A regular remitter profile on a new RP account (tenant sweep, N-07-T12)."""
    import datetime as dt

    from numo9.tax.registrations import create_registration

    from .profiles import create_profile, profile_on
    from .seed import seed_rules

    seed_rules()
    found = profile_on(organisation, dt.date(2026, 12, 1))
    if found is not None:
        return found
    registration = create_registration(organisation, type="rp", number="123456782RP0001")
    return create_profile(
        organisation,
        registration=registration,
        remitter_type="regular",
        effective_from=dt.date(2026, 1, 1),
    )


def _sweep_remittance(organisation: Any) -> Any:
    """A November 2026 remittance (tenant sweep, N-07-T12)."""
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .models import Remittance

    profile = _sweep_profile(organisation)
    with org_context(organisation):
        found = Remittance.objects.filter(period_start=dt.date(2026, 11, 1)).first()
        if found is not None:
            return found
        return Remittance.objects.create(
            organisation=organisation,
            profile=profile,
            registration=profile.registration,
            remitter_type="regular",
            period_start=dt.date(2026, 11, 1),
            period_end=dt.date(2026, 11, 30),
            nominal_due_date=dt.date(2026, 12, 15),
            due_date=dt.date(2026, 12, 15),
        )
