"""Statutory holiday calendar (N-13-T02).

``StatHolidayCalendar`` — the statutory (general / public) holidays of one jurisdiction for one
year: the 13 provinces and territories under their employment-standards statute, and federal
(``FED``) for federally regulated employers under the *Canada Labour Code*. Platform data (the
same for every organisation; tenancy allow-list), seeded 2026–2027 from
``data/stat_holidays.json`` and flagged ``client_confirmed = False`` until the client confirms it
(phase plan §1.5). The Platform Owner edits it (add, move or remove a day) for everyone.

``StatHoliday`` — one holiday of a calendar: a stable ``code`` (``victoria_day``), its English and
French names, the ``date`` and the ``observed_on`` day off — the same day, or for a holiday on a
Saturday or Sunday the next working day that is not already a holiday (Boxing Day Sat
2026-12-26 → Mon 2026-12-28). Leave and pay runs count the observed day.

``OrgStatHoliday`` — an organisation's own change to the calendar of a jurisdiction: an **added**
holiday (a civic holiday the employer grants; Easter Monday for a Quebec employer that chooses it
over Good Friday) or a **hidden** platform holiday (that Good Friday), with a required reason;
audited and isolated by row-level security.

The calendar is read through ``numo9.holidays.services`` (``holidays_between``,
``is_stat_holiday``, ``working_days_between``).
"""

from __future__ import annotations

import datetime as dt
from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.payroll.jurisdictions import Jurisdiction
from numo9.tenancy.models import OrgOwnedModel

#: A weekend holiday's observed day is at most this many days later (Sat Christmas → Mon,
#: Sun Boxing Day → Tue).
MAX_OBSERVED_SHIFT = dt.timedelta(days=4)
FIRST_YEAR, LAST_YEAR = 2000, 2100


class HolidayError(ValidationError):
    """A refused calendar change: ``{field: [error]}`` with stable ``holidays.…`` codes."""

    @classmethod
    def on(cls, field: str, message: Any, code: str) -> HolidayError:
        return cls({field: ValidationError(message, code=code)})


def _check_days(date: dt.date | None, observed_on: dt.date | None) -> None:
    if date is None:
        raise HolidayError.on("date", _("Give the holiday's date."), "holidays.date")
    if observed_on is None:
        return
    if observed_on < date or observed_on - date > MAX_OBSERVED_SHIFT:
        raise HolidayError.on(
            "observed_on",
            _("The day off is the holiday itself or a day in the 4 days after it."),
            "holidays.observed",
        )
    if observed_on.weekday() >= 5:
        raise HolidayError.on(
            "observed_on",
            _("The day off of a holiday can't be a Saturday or Sunday."),
            "holidays.observed_weekend",
        )


class StatHolidayCalendar(models.Model):
    """The statutory holidays of one jurisdiction for one year (module docstring)."""

    jurisdiction = models.CharField(_("jurisdiction"), max_length=3, choices=Jurisdiction.choices)
    year = models.PositiveSmallIntegerField(_("year"))
    source = models.CharField(
        _("source"), max_length=300, help_text=_("The statute or official page the list is from.")
    )
    note = models.CharField(_("note"), max_length=500, blank=True)
    client_confirmed = models.BooleanField(
        _("confirmed by the client"),
        default=False,
        help_text=_("Seeded calendars stay unconfirmed until the client confirms them."),
    )
    confirmed_on = models.DateField(_("confirmed on"), null=True, blank=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ("jurisdiction", "year")
        verbose_name = _("statutory holiday calendar")
        verbose_name_plural = _("statutory holiday calendars")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("jurisdiction", "year"), name="holidays_calendar_unique_year"
            ),
            models.CheckConstraint(
                condition=models.Q(jurisdiction__in=Jurisdiction.values),
                name="holidays_calendar_jurisdiction_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(year__gte=FIRST_YEAR, year__lte=LAST_YEAR),
                name="holidays_calendar_year_range",
            ),
            models.CheckConstraint(
                condition=models.Q(confirmed_on__isnull=True) | models.Q(client_confirmed=True),
                name="holidays_calendar_confirmed_on",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.jurisdiction} {self.year}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if kwargs.get("update_fields") is None:
            self.clean()
        super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()
        if self.jurisdiction not in Jurisdiction.values:
            raise HolidayError.on(
                "jurisdiction",
                _("Choose a province, a territory or Federal."),
                "holidays.jurisdiction",
            )
        if not FIRST_YEAR <= (self.year or 0) <= LAST_YEAR:
            raise HolidayError.on(
                "year", _("The year must be between 2000 and 2100."), "holidays.year"
            )
        if self.confirmed_on is not None and not self.client_confirmed:
            raise HolidayError.on(
                "confirmed_on",
                _("Only a calendar the client confirmed has a confirmation date."),
                "holidays.confirmed_on",
            )

    def confirm(self, on: dt.date) -> None:
        """Record the client's confirmation of this calendar (phase plan §1.5)."""
        self.client_confirmed = True
        self.confirmed_on = on
        self.save()


class StatHoliday(models.Model):
    """One holiday of a platform calendar (module docstring)."""

    calendar = models.ForeignKey(
        StatHolidayCalendar,
        on_delete=models.CASCADE,
        related_name="holidays",
        verbose_name=_("calendar"),
    )
    code = models.SlugField(_("code"), max_length=48, allow_unicode=False)
    name = models.CharField(_("name"), max_length=100)
    name_fr = models.CharField(_("name (French)"), max_length=100, blank=True)
    date = models.DateField(_("date"))
    observed_on = models.DateField(
        _("day off"),
        help_text=_("The holiday itself, or the next working day when it falls on a weekend."),
    )
    note = models.CharField(_("note"), max_length=300, blank=True)

    class Meta:
        ordering = ("calendar", "date", "code")
        verbose_name = _("statutory holiday")
        verbose_name_plural = _("statutory holidays")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=("calendar", "code"), name="holidays_holiday_code"),
            models.UniqueConstraint(fields=("calendar", "date"), name="holidays_holiday_date"),
            models.CheckConstraint(
                condition=models.Q(observed_on__gte=models.F("date")),
                name="holidays_holiday_observed_after",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} {self.date.isoformat()}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if kwargs.get("update_fields") is None:
            self.clean()
        super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()
        self.name = (self.name or "").strip()
        if not self.name:
            raise HolidayError.on("name", _("Give the holiday a name."), "holidays.name")
        if not self.code:
            self.code = slugify(self.name).replace("-", "_")[:48]
        if self.observed_on is None and self.date is not None:
            self.observed_on = self.date
        _check_days(self.date, self.observed_on)
        if self.calendar_id and self.date.year != self.calendar.year:
            raise HolidayError.on(
                "date",
                _("The date must be in %(year)s, the calendar's year.")
                % {"year": self.calendar.year},
                "holidays.year_mismatch",
            )


class OrgHolidayAction(models.TextChoices):
    ADD = "add", _("Added by the organisation")
    HIDE = "hide", _("Hidden for the organisation")


class OrgStatHoliday(AuditedModel, OrgOwnedModel):
    """An organisation's own addition to, or hidden day of, a jurisdiction's calendar.

    - ``add`` — ``name``, ``date`` and ``observed_on`` (defaults to the date) of a holiday the
      employer grants (a civic holiday; Easter Monday for a Quebec employer);
    - ``hide`` — ``code`` and ``date`` of the platform holiday the organisation does not observe
      (Good Friday for that Quebec employer); the platform holiday must exist.

    ``reason`` is required: the change affects leave and pay (audited).
    """

    jurisdiction = models.CharField(_("jurisdiction"), max_length=3, choices=Jurisdiction.choices)
    action = models.CharField(_("change"), max_length=4, choices=OrgHolidayAction.choices)
    code = models.SlugField(_("code"), max_length=48, blank=True)
    name = models.CharField(_("name"), max_length=100, blank=True)
    name_fr = models.CharField(_("name (French)"), max_length=100, blank=True)
    date = models.DateField(_("date"))
    observed_on = models.DateField(_("day off"), null=True, blank=True)
    reason = models.CharField(_("reason"), max_length=300)

    class Meta:
        ordering = ("jurisdiction", "date")
        verbose_name = _("organisation holiday")
        verbose_name_plural = _("organisation holidays")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "jurisdiction", "action", "date"),
                condition=models.Q(deleted_at__isnull=True),
                name="holidays_org_unique_day",
            ),
            models.CheckConstraint(
                condition=models.Q(jurisdiction__in=Jurisdiction.values),
                name="holidays_org_jurisdiction_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(action__in=OrgHolidayAction.values),
                name="holidays_org_action_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(reason=""), name="holidays_org_reason_given"
            ),
            models.CheckConstraint(
                condition=~models.Q(action="add", name=""), name="holidays_org_add_named"
            ),
            models.CheckConstraint(
                condition=models.Q(observed_on__isnull=True)
                | models.Q(observed_on__gte=models.F("date")),
                name="holidays_org_observed_after",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.action} {self.jurisdiction} {self.date.isoformat()}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if kwargs.get("update_fields") is None:
            self.clean()
        super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()
        self.reason = (self.reason or "").strip()
        self.name = (self.name or "").strip()
        if self.jurisdiction not in Jurisdiction.values:
            raise HolidayError.on(
                "jurisdiction",
                _("Choose a province, a territory or Federal."),
                "holidays.jurisdiction",
            )
        if not self.reason:
            raise HolidayError.on(
                "reason",
                _("Say why: the change affects leave and pay, and goes to the audit log."),
                "holidays.reason",
            )
        if self.action == OrgHolidayAction.ADD:
            if not self.name:
                raise HolidayError.on("name", _("Give the holiday a name."), "holidays.name")
            if not self.code:
                self.code = slugify(self.name).replace("-", "_")[:48]
            if self.observed_on is None and self.date is not None:
                self.observed_on = self.date
            _check_days(self.date, self.observed_on)
        elif self.action == OrgHolidayAction.HIDE:
            if self.date is None:
                raise HolidayError.on("date", _("Give the holiday's date."), "holidays.date")
            platform = StatHoliday.objects.filter(
                calendar__jurisdiction=self.jurisdiction, date=self.date
            ).first()
            if platform is None:
                raise HolidayError.on(
                    "date",
                    _("There is no statutory holiday on %(date)s in this calendar to hide.")
                    % {"date": self.date.isoformat()},
                    "holidays.nothing_to_hide",
                )
            self.code, self.name, self.observed_on = platform.code, platform.name, None
        else:
            raise HolidayError.on("action", _("Add or hide a holiday."), "holidays.action")
