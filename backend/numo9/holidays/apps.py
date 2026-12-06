from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class HolidaysConfig(AppConfig):
    """Statutory holiday calendar (N-13-T02, People: Payroll) — shared reference data.

    One ``StatHolidayCalendar`` per jurisdiction (the 13 provinces and territories and federal)
    and year, with its ``StatHoliday`` days, seeded from the employment-standards statutes and
    editable by the Platform Owner; an organisation adds or hides days for itself
    (``OrgStatHoliday``). Read through ``numo9.holidays.services`` by leave working days
    (M-03-T08), pay periods and stat-holiday pay (N-02-T03, N-13) and remittance due dates
    (N-07-T04)."""

    name = "numo9.holidays"
    label = "holidays"
    verbose_name = _("Statutory holidays")

    def ready(self) -> None:
        from django.db.models.signals import post_save

        from numo9.payroll.models import PayRun

        from .vacation import on_run_saved

        # Vacation pay accrual of a posted run into the M-03 balance, reversed when the run is
        # voided (N-13-T07) — a receiver, so the payroll posting service is unchanged.
        post_save.connect(on_run_saved, sender=PayRun, dispatch_uid="holidays_vacation_accrual")
        register_calculators()


def register_calculators() -> None:
    """The pay-run seams (``numo9.payroll.runs.CALCULATORS`` and
    ``numo9.payroll.population.POPULATION_HOOKS``): right after N-03's pay items, before the
    employer contributions, the bases and N-04's statutory engine — statutory holiday pay and
    premium (N-13-T09), then vacation pay (N-13-T08), which counts the holiday pay as
    vacationable. The payroll app is installed before this one, so its calculators are already
    in place."""
    from numo9.payroll.items import apply_pay_items
    from numo9.payroll.population import POPULATION_HOOKS
    from numo9.payroll.runs import CALCULATORS

    from .payrun import apply_stat_holiday_pay
    from .vacation import apply_vacation_pay

    for chain in (CALCULATORS, POPULATION_HOOKS):
        anchor = chain.index(apply_pay_items) + 1 if apply_pay_items in chain else len(chain)
        for step in (apply_stat_holiday_pay, apply_vacation_pay):
            if step not in chain:
                chain.insert(anchor, step)
            anchor = chain.index(step) + 1
