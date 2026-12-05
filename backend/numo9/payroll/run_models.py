"""Pay schedules and pay runs (N-02).

Imported by ``numo9.payroll.models`` (Django finds the models there); kept in their own module so
the CRA tables (N-12) and the pay-run models evolve separately. Every model here is organisation
data (``OrgOwnedModel``, row-level security).

``PaySchedule`` (N-02-T02) — how often a group of workers is paid:

- ``name`` — unique in the organisation among live schedules ("Bi-weekly staff");
- ``frequency`` — weekly, bi-weekly, semi-monthly or monthly; ``periods_per_year`` — the pay
  periods a year **for annualisation** (T4127 factor *P*): 52, 26, 24 or 12, always the
  frequency's standard number (a year with 27 bi-weekly pay dates keeps P = 26; the period
  generator, N-02-T03, flags it);
- ``anchor_date`` — the first day of one pay period; periods repeat from it (weekly / bi-weekly:
  any day; semi-monthly: the 1st or the 16th — periods 1st–15th and 16th–month end; monthly: the
  1st to the 28th);
- ``pay_date_offset_days`` — the pay date is the period's last day plus this many days (−7 …
  31: 0 pays on the last day, 6 pays the Friday after a Saturday period end);
- ``holiday_rule`` — when the pay date falls on a weekend or statutory holiday: the previous
  business day (default), the next one, or no adjustment; ``holiday_jurisdiction`` — whose
  statutory holidays count (empty = the organisation's province; the calendar is N-13's);
- ``active`` — inactive schedules keep their runs but take no new ones.

Changes are audited (A-04); a schedule is archived (soft delete), never deleted.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.orgsettings.validators import Province
from numo9.tenancy.models import OrgOwnedModel


class PayFrequency(models.TextChoices):
    WEEKLY = "weekly", _("Weekly")
    BIWEEKLY = "biweekly", _("Bi-weekly")
    SEMI_MONTHLY = "semi_monthly", _("Semi-monthly")
    MONTHLY = "monthly", _("Monthly")


#: Pay periods a year per frequency (T4127 factor P).
PERIODS_PER_YEAR: dict[str, int] = {
    PayFrequency.WEEKLY: 52,
    PayFrequency.BIWEEKLY: 26,
    PayFrequency.SEMI_MONTHLY: 24,
    PayFrequency.MONTHLY: 12,
}


class HolidayRule(models.TextChoices):
    PREVIOUS_BUSINESS_DAY = "previous", _("Previous business day")
    NEXT_BUSINESS_DAY = "next", _("Next business day")
    NONE = "none", _("No adjustment")


OFFSET_MIN = -7
OFFSET_MAX = 31


class PayScheduleError(ValidationError):
    """A refused pay-schedule change: ``{field: [error]}`` with ``payroll.schedule.…`` codes."""


class PaySchedule(AuditedModel, OrgOwnedModel):
    """How often a group of workers is paid (module docstring)."""

    name = models.CharField(_("name"), max_length=100)
    frequency = models.CharField(_("frequency"), max_length=16, choices=PayFrequency.choices)
    periods_per_year = models.PositiveSmallIntegerField(
        _("pay periods a year"),
        help_text=_("Used to annualise pay for income tax (T4127 factor P)."),
    )
    anchor_date = models.DateField(
        _("first day of a pay period"),
        help_text=_("Pay periods repeat from this day."),
    )
    pay_date_offset_days = models.SmallIntegerField(
        _("days from period end to pay date"),
        default=0,
        help_text=_("0 pays on the last day of the period; 6 pays six days after it."),
    )
    holiday_rule = models.CharField(
        _("pay date on a holiday or weekend"),
        max_length=10,
        choices=HolidayRule.choices,
        default=HolidayRule.PREVIOUS_BUSINESS_DAY,
    )
    holiday_jurisdiction = models.CharField(
        _("statutory holidays of"),
        max_length=2,
        choices=Province.choices,
        blank=True,
        help_text=_("Empty: the organisation's province."),
    )
    active = models.BooleanField(_("active"), default=True)

    class Meta:
        ordering = ("name", "id")
        verbose_name = _("pay schedule")
        verbose_name_plural = _("pay schedules")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                Lower("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="payroll_schedule_name_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(frequency__in=PayFrequency.values),
                name="payroll_schedule_frequency_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    *[
                        models.Q(frequency=frequency, periods_per_year=count)
                        for frequency, count in PERIODS_PER_YEAR.items()
                    ],
                    _connector=models.Q.OR,
                ),
                name="payroll_schedule_periods_match_frequency",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    pay_date_offset_days__gte=OFFSET_MIN, pay_date_offset_days__lte=OFFSET_MAX
                ),
                name="payroll_schedule_offset_range",
            ),
            models.CheckConstraint(
                condition=models.Q(holiday_rule__in=HolidayRule.values),
                name="payroll_schedule_holiday_rule_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(frequency=PayFrequency.SEMI_MONTHLY)
                | models.Q(anchor_date__day__in=(1, 16)),
                name="payroll_schedule_semi_monthly_anchor",
            ),
            models.CheckConstraint(
                condition=~models.Q(frequency=PayFrequency.MONTHLY)
                | models.Q(anchor_date__day__lte=28),
                name="payroll_schedule_monthly_anchor",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.frequency in PERIODS_PER_YEAR:
            self.periods_per_year = PERIODS_PER_YEAR[self.frequency]
        super().save(*args, **kwargs)

    def clean_fields(self, exclude: Any = None) -> None:
        if self.frequency in PERIODS_PER_YEAR:  # derived, never typed
            self.periods_per_year = PERIODS_PER_YEAR[self.frequency]
        super().clean_fields(exclude=exclude)

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str, **params: Any) -> None:
            errors.setdefault(field, []).append(
                ValidationError(message, code=code, params=params or None)
            )

        self.name = " ".join((self.name or "").split())
        if not self.name:
            refuse("name", _("Give the pay schedule a name."), "payroll.schedule.name")
        elif self._name_taken():
            refuse(
                "name",
                _("There's already a pay schedule called %(name)s."),
                "payroll.schedule.name_taken",
                name=self.name,
            )
        if self.frequency in PERIODS_PER_YEAR:
            self.periods_per_year = PERIODS_PER_YEAR[self.frequency]
        else:
            refuse(
                "frequency",
                _("Choose weekly, bi-weekly, semi-monthly or monthly."),
                "payroll.schedule.frequency",
            )
        if self.anchor_date is not None:
            day = self.anchor_date.day
            if self.frequency == PayFrequency.SEMI_MONTHLY and day not in (1, 16):
                refuse(
                    "anchor_date",
                    _(
                        "Semi-monthly periods run from the 1st to the 15th and from the 16th to "
                        "the end of the month: start on the 1st or the 16th."
                    ),
                    "payroll.schedule.anchor_semi_monthly",
                )
            if self.frequency == PayFrequency.MONTHLY and day > 28:
                refuse(
                    "anchor_date",
                    _("Monthly periods start on the 1st to the 28th, so every month has one."),
                    "payroll.schedule.anchor_monthly",
                )
        offset = self.pay_date_offset_days
        if offset is not None and not OFFSET_MIN <= offset <= OFFSET_MAX:
            refuse(
                "pay_date_offset_days",
                _("The pay date is from %(min)s to %(max)s days after the last day of the period."),
                "payroll.schedule.offset",
                min=OFFSET_MIN,
                max=OFFSET_MAX,
            )
        if errors:
            raise PayScheduleError(errors)

    def _name_taken(self) -> bool:
        others = PaySchedule.objects.filter(
            organisation_id=self.organisation_id, name__iexact=self.name, deleted_at__isnull=True
        )
        if self.pk:
            others = others.exclude(pk=self.pk)
        return others.exists()

    def nominal_pay_date(self, period_end: dt.date) -> dt.date:
        """The period's last day plus the offset — before any holiday adjustment (N-02-T03)."""
        return period_end + dt.timedelta(days=self.pay_date_offset_days)
