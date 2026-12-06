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

``StatPayRule`` (N-13-T03) — how statutory holiday pay is earned and computed in a jurisdiction
(eligibility, lookback window, divisor, premium for hours worked), effective-dated platform data
seeded for ON, BC, AB, QC, NS, MB, SK and federal (class docstring). Read by the eligibility
evaluator (``numo9.holidays.eligibility``), the calculator (``numo9.holidays.statpay``) and the
premium calculation (``numo9.holidays.premium``).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any, ClassVar

from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import RangeOperators
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.leave.models import DateRange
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


# ---- statutory holiday pay rules (N-13-T03) ----------------------------------------------------


class EarningKind(models.TextChoices):
    """The kinds of earnings a stat-pay rule counts in its lookback window (``included_earnings``).

    Pay-run items map to these when the run integration (N-13-T09) builds the earnings input."""

    REGULAR = "regular", _("Regular wages")
    OVERTIME = "overtime", _("Overtime pay")
    COMMISSION = "commission", _("Commission")
    VACATION_PAY = "vacation_pay", _("Vacation pay")
    STAT_HOLIDAY_PAY = "stat_holiday_pay", _("Statutory holiday pay")
    HOLIDAY_PREMIUM = "holiday_premium", _("Holiday premium")
    PAID_SICK = "paid_sick", _("Paid sick leave")
    OTHER = "other", _("Other earnings")


class StatPayVariant(models.TextChoices):
    """Who a rule is for: most employees, or employees paid wholly or partly on commission where
    the statute has its own formula (federal and Quebec: 1/60 of 12 weeks)."""

    STANDARD = "standard", _("Standard")
    COMMISSION = "commission", _("Paid on commission")


class LookbackBasis(models.TextChoices):
    """Where a rule's earnings window ends (``lookback_length`` units before it).

    - ``weeks_before_holiday_week`` — whole weeks before the week the holiday is in (Ontario
      "4 work weeks before the work week", Quebec, federal);
    - ``weeks_before_holiday`` — weeks immediately before the holiday (Alberta, Manitoba,
      Saskatchewan);
    - ``days_before_holiday`` — calendar days immediately before it (British Columbia, Nova
      Scotia: 30 days)."""

    WEEKS_BEFORE_HOLIDAY_WEEK = "weeks_before_holiday_week", _("Weeks before the holiday's week")
    WEEKS_BEFORE_HOLIDAY = "weeks_before_holiday", _("Weeks before the holiday")
    DAYS_BEFORE_HOLIDAY = "days_before_holiday", _("Calendar days before the holiday")


class DivisorMethod(models.TextChoices):
    """``fixed`` — the window's earnings ÷ ``divisor`` (20 = 5 % = one twentieth); ``days_worked``
    — an average day's pay: ÷ the days worked in the window (BC, AB, NS)."""

    FIXED = "fixed", _("Fixed divisor")
    DAYS_WORKED = "days_worked", _("Days worked in the window (average day's pay)")


class StatPayRuleQuerySet(models.QuerySet["StatPayRule"]):
    def on(self, day: dt.date) -> StatPayRuleQuerySet:
        """The rule versions in force on ``day``."""
        return self.filter(effective_from__lte=day).filter(
            models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=day)
        )


class StatPayRule(models.Model):
    """How statutory holiday pay is earned and computed in one jurisdiction — data, not code.

    Platform data (the same for every organisation; tenancy allow-list), effective-dated per
    (jurisdiction, variant), seeded from ``data/stat_pay_rules.json`` for ON, BC, AB, QC, NS, MB,
    SK and federal with the statute as ``source`` and a confidence note; ``client_confirmed`` stays
    false until the client confirms the rule (phase plan §1.5) and screens show an amber "Check"
    meanwhile (wireframe N-13.2, marker 6).

    Eligibility (read by ``numo9.holidays.eligibility``):

    - ``min_days_employed`` — calendar days employed before the holiday (BC 30);
    - ``qualifying_days`` of the ``qualifying_window_days`` calendar days before the holiday
      worked (BC 15 of 30, AB 30 of 365) — ``qualifying_counts_paid_days_off`` also counts paid
      days off ("entitled to pay", NS);
    - ``requires_adjacent_days`` — worked the last scheduled day before and the first scheduled
      day after the holiday, unless excused (ON, AB, QC, NS, MB);
    - ``regular_day_weeks`` of ``regular_day_window_weeks`` — the holiday is pay-bearing only on a
      regular work day: worked on that weekday in at least 5 of the 9 weeks before (AB);
    - ``forfeit_on_no_show`` — scheduled to work the holiday and absent without excuse.

    Amount (``numo9.holidays.statpay``): the ``included_earnings`` kinds earned in the lookback
    window (``lookback_basis`` × ``lookback_length``) ÷ ``divisor`` (``fixed``) or ÷ the days
    worked in the window (``days_worked``, + paid days off when ``divisor_counts_paid_days_off``).

    Holiday worked (``numo9.holidays.premium``): hours × regular rate × ``premium_multiplier``
    (above ``premium_hours_cap`` hours: × ``premium_multiplier_after_cap``, BC 2× after 12 h) plus
    the holiday pay; an employee who isn't eligible gets × ``ineligible_multiplier``; where
    ``substitute_day_allowed`` the employer may instead pay × ``substitute_multiplier`` (straight
    time) and give a substitute day off with the holiday pay.
    """

    jurisdiction = models.CharField(_("jurisdiction"), max_length=3, choices=Jurisdiction.choices)
    variant = models.CharField(
        _("variant"),
        max_length=12,
        choices=StatPayVariant.choices,
        default=StatPayVariant.STANDARD,
    )
    effective_from = models.DateField(_("effective from"))
    effective_to = models.DateField(_("effective to"), null=True, blank=True)
    # Eligibility
    min_days_employed = models.PositiveSmallIntegerField(
        _("days employed before the holiday"), default=0
    )
    qualifying_days = models.PositiveSmallIntegerField(
        _("days worked to qualify"), null=True, blank=True
    )
    qualifying_window_days = models.PositiveSmallIntegerField(
        _("qualifying window (calendar days)"), null=True, blank=True
    )
    qualifying_counts_paid_days_off = models.BooleanField(
        _("paid days off count to qualify"), default=False
    )
    requires_adjacent_days = models.BooleanField(
        _("must work the scheduled days before and after"), default=False
    )
    regular_day_weeks = models.PositiveSmallIntegerField(
        _("weeks worked on the holiday's weekday"), null=True, blank=True
    )
    regular_day_window_weeks = models.PositiveSmallIntegerField(
        _("regular-day window (weeks)"), null=True, blank=True
    )
    forfeit_on_no_show = models.BooleanField(
        _("no pay when absent on a scheduled holiday"), default=True
    )
    # Amount
    lookback_basis = models.CharField(
        _("lookback window"), max_length=32, choices=LookbackBasis.choices
    )
    lookback_length = models.PositiveSmallIntegerField(_("lookback length"))
    included_earnings = models.JSONField(
        _("earnings counted"),
        default=list,
        help_text=_("The kinds of earnings in the window that count, e.g. regular wages."),
    )
    divisor_method = models.CharField(_("divisor"), max_length=12, choices=DivisorMethod.choices)
    divisor = models.DecimalField(
        _("fixed divisor"), max_digits=6, decimal_places=2, null=True, blank=True
    )
    divisor_counts_paid_days_off = models.BooleanField(
        _("paid days off count as days worked"), default=False
    )
    # Holiday worked
    premium_multiplier = models.DecimalField(
        _("premium multiplier"), max_digits=4, decimal_places=2, default=Decimal("1.50")
    )
    premium_hours_cap = models.DecimalField(
        _("premium hours cap"), max_digits=5, decimal_places=2, null=True, blank=True
    )
    premium_multiplier_after_cap = models.DecimalField(
        _("multiplier after the cap"), max_digits=4, decimal_places=2, null=True, blank=True
    )
    ineligible_multiplier = models.DecimalField(
        _("multiplier when not eligible"),
        max_digits=4,
        decimal_places=2,
        default=Decimal("1.50"),
    )
    substitute_day_allowed = models.BooleanField(_("substitute day allowed"), default=False)
    substitute_multiplier = models.DecimalField(
        _("multiplier with a substitute day"),
        max_digits=4,
        decimal_places=2,
        default=Decimal("1.00"),
    )
    source = models.CharField(
        _("source"), max_length=300, help_text=_("The statute or official page the rule is from.")
    )
    note = models.TextField(_("note"), blank=True)
    client_confirmed = models.BooleanField(
        _("confirmed by the client"),
        default=False,
        help_text=_("Seeded rules stay unconfirmed until the client confirms them."),
    )
    confirmed_on = models.DateField(_("confirmed on"), null=True, blank=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    objects: ClassVar[Any] = StatPayRuleQuerySet.as_manager()

    class Meta:
        ordering = ("jurisdiction", "variant", "effective_from")
        verbose_name = _("statutory holiday pay rule")
        verbose_name_plural = _("statutory holiday pay rules")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("jurisdiction", "variant", "effective_from"),
                name="holidays_statpay_unique_start",
            ),
            models.CheckConstraint(
                condition=models.Q(jurisdiction__in=Jurisdiction.values),
                name="holidays_statpay_jurisdiction_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(variant__in=StatPayVariant.values),
                name="holidays_statpay_variant_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(lookback_basis__in=LookbackBasis.values),
                name="holidays_statpay_lookback_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(lookback_length__gt=0), name="holidays_statpay_lookback_length"
            ),
            models.CheckConstraint(
                condition=models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F("effective_from")),
                name="holidays_statpay_dates_ordered",
            ),
            models.CheckConstraint(
                condition=models.Q(divisor_method="fixed", divisor__isnull=False, divisor__gt=0)
                | models.Q(divisor_method="days_worked", divisor__isnull=True),
                name="holidays_statpay_divisor",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    qualifying_days__isnull=True, qualifying_window_days__isnull=True
                )
                | models.Q(
                    qualifying_days__isnull=False,
                    qualifying_window_days__isnull=False,
                    qualifying_days__gt=0,
                    qualifying_window_days__gte=models.F("qualifying_days"),
                ),
                name="holidays_statpay_qualifying",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    regular_day_weeks__isnull=True, regular_day_window_weeks__isnull=True
                )
                | models.Q(
                    regular_day_weeks__isnull=False,
                    regular_day_window_weeks__isnull=False,
                    regular_day_weeks__gt=0,
                    regular_day_window_weeks__gte=models.F("regular_day_weeks"),
                ),
                name="holidays_statpay_regular_day",
            ),
            models.CheckConstraint(
                condition=models.Q(premium_multiplier__gte=1)
                & models.Q(ineligible_multiplier__gte=1)
                & models.Q(substitute_multiplier__gte=1),
                name="holidays_statpay_multipliers",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    premium_hours_cap__isnull=True, premium_multiplier_after_cap__isnull=True
                )
                | models.Q(
                    premium_hours_cap__isnull=False,
                    premium_multiplier_after_cap__isnull=False,
                    premium_hours_cap__gt=0,
                    premium_multiplier_after_cap__gte=1,
                ),
                name="holidays_statpay_premium_cap",
            ),
            models.CheckConstraint(
                condition=models.Q(confirmed_on__isnull=True) | models.Q(client_confirmed=True),
                name="holidays_statpay_confirmed_on",
            ),
            # PostgreSQL only (btree_gist): PostgresOnlyAddConstraint in the migration.
            ExclusionConstraint(
                name="holidays_statpay_no_overlap",
                index_type="GIST",
                expressions=[
                    ("jurisdiction", RangeOperators.EQUAL),
                    ("variant", RangeOperators.EQUAL),
                    (
                        DateRange("effective_from", "effective_to", models.Value("[]")),
                        RangeOperators.OVERLAPS,
                    ),
                ],
                violation_error_code="holidays.statpay.overlap",
                violation_error_message=_(
                    "Another version of this stat-pay rule is already in force on some of these "
                    "days."
                ),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.jurisdiction} {self.variant} from {self.effective_from.isoformat()}"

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
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise HolidayError.on(
                "effective_to", _("A rule can't end before it starts."), "holidays.statpay.dates"
            )
        kinds = self.included_earnings
        if (
            not isinstance(kinds, list)
            or not kinds
            or any(kind not in EarningKind.values for kind in kinds)
            or len(set(kinds)) != len(kinds)
        ):
            raise HolidayError.on(
                "included_earnings",
                _("List the kinds of earnings the rule counts, each once, from the known kinds."),
                "holidays.statpay.earnings",
            )
        if self.divisor_method == DivisorMethod.FIXED:
            if self.divisor is None or self.divisor <= 0:
                raise HolidayError.on(
                    "divisor",
                    _("A fixed divisor must be above zero, e.g. 20."),
                    "holidays.statpay.divisor",
                )
        elif self.divisor_method == DivisorMethod.DAYS_WORKED:
            self.divisor = None
        else:
            raise HolidayError.on(
                "divisor_method", _("Choose how the pay is divided."), "holidays.statpay.divisor"
            )
        if (self.qualifying_days is None) != (self.qualifying_window_days is None) or (
            self.qualifying_days is not None
            and self.qualifying_window_days is not None
            and not 0 < self.qualifying_days <= self.qualifying_window_days
        ):
            raise HolidayError.on(
                "qualifying_days",
                _("Give both the days to work and the window they're counted in (days ≤ window)."),
                "holidays.statpay.qualifying",
            )
        if (self.regular_day_weeks is None) != (self.regular_day_window_weeks is None) or (
            self.regular_day_weeks is not None
            and self.regular_day_window_weeks is not None
            and not 0 < self.regular_day_weeks <= self.regular_day_window_weeks
        ):
            raise HolidayError.on(
                "regular_day_weeks",
                _("Give both the weeks worked on that weekday and the window (weeks ≤ window)."),
                "holidays.statpay.regular_day",
            )
        for field in ("premium_multiplier", "ineligible_multiplier", "substitute_multiplier"):
            if getattr(self, field) is None or getattr(self, field) < 1:
                raise HolidayError.on(
                    field, _("A multiplier is at least 1."), "holidays.statpay.multiplier"
                )
        if (self.premium_hours_cap is None) != (self.premium_multiplier_after_cap is None) or (
            self.premium_hours_cap is not None
            and self.premium_multiplier_after_cap is not None
            and (self.premium_hours_cap <= 0 or self.premium_multiplier_after_cap < 1)
        ):
            raise HolidayError.on(
                "premium_hours_cap",
                _("Give both the hours cap and the multiplier after it."),
                "holidays.statpay.premium_cap",
            )
        if self.confirmed_on is not None and not self.client_confirmed:
            raise HolidayError.on(
                "confirmed_on",
                _("Only a rule the client confirmed has a confirmation date."),
                "holidays.confirmed_on",
            )

    def confirm(self, on: dt.date) -> None:
        """Record the client's confirmation of this rule (phase plan §1.5)."""
        self.client_confirmed = True
        self.confirmed_on = on
        self.save()


def stat_pay_rule_for(
    jurisdiction: str,
    on: dt.date,
    variant: str = StatPayVariant.STANDARD,
    hire_date: dt.date | None = None,
) -> StatPayRule | None:
    """The rule version in force on ``on`` (the holiday) for a jurisdiction and variant.

    A non-standard variant falls back to the standard rule where the statute has none, and when
    the employee hasn't been employed its ``min_days_employed`` (federal commission formula: 12
    weeks of continuous employment) — ``hire_date`` given. ``None`` when the jurisdiction has no
    rule in force that day (never "no stat pay": callers say so)."""
    rules = StatPayRule.objects.on(on).filter(jurisdiction=jurisdiction)
    if variant != StatPayVariant.STANDARD:
        special = rules.filter(variant=variant).first()
        if special is not None and (
            hire_date is None or (on - hire_date).days >= special.min_days_employed
        ):
            return special
    rule: StatPayRule | None = rules.filter(variant=StatPayVariant.STANDARD).first()
    return rule


# ---- pay-run attendance around a holiday (N-13-T09) ---------------------------------------------


class HolidayAttendance(AuditedModel, OrgOwnedModel):
    """What the payroll officer records for one employee and one holiday of a pay run's
    "Statutory holidays in this period" panel (N-13-T09 / T11) — the exceptions to the regular
    schedule the run integration assumes (every scheduled day worked, approved leave off):

    - ``holiday`` — the day off (the observed day of a weekend holiday);
    - ``hours_worked`` on the holiday (premium pay, N-13-T06) and ``substitute_day`` — a
      substitute day off instead of the premium, where the rule allows it;
    - ``absent_days`` — scheduled days the employee was absent **without** a reason (ISO dates):
      the last scheduled day before / first after a holiday, a no-show on the holiday;
    - ``note``.

    One row per run, employee and holiday; deleted with the run's line (cascade on the run).
    Audited (old → new), isolated by row-level security.
    """

    run = models.ForeignKey(
        "payroll.PayRun",
        on_delete=models.CASCADE,
        related_name="holiday_attendance",
        verbose_name=_("pay run"),
    )
    worker = models.ForeignKey(
        "people.Worker",
        on_delete=models.CASCADE,
        related_name="holiday_attendance",
        verbose_name=_("employee"),
    )
    holiday = models.DateField(_("holiday"))
    hours_worked = models.DecimalField(
        _("hours worked on the holiday"), max_digits=5, decimal_places=2, default=Decimal("0")
    )
    substitute_day = models.BooleanField(_("substitute day off instead of premium"), default=False)
    absent_days = models.JSONField(
        _("days absent without reason"), default=list, blank=True, help_text=_("ISO dates.")
    )
    note = models.CharField(_("note"), max_length=300, blank=True)

    class Meta:
        ordering = ("run", "holiday", "id")
        verbose_name = _("holiday attendance")
        verbose_name_plural = _("holiday attendance")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("run", "worker", "holiday"), name="holidays_attendance_once"
            ),
            models.CheckConstraint(
                condition=models.Q(hours_worked__gte=0, hours_worked__lte=24),
                name="holidays_attendance_hours_range",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.worker_id} {self.holiday.isoformat()}"

    def clean(self) -> None:
        super().clean()
        days = self.absent_days or []
        if not isinstance(days, list):
            raise HolidayError.on(
                "absent_days", _("Give the days absent as a list of dates."), "holidays.absent"
            )
        parsed = []
        for value in days:
            try:
                parsed.append(dt.date.fromisoformat(str(value)))
            except ValueError as error:
                raise HolidayError.on(
                    "absent_days",
                    _("%(value)s isn't a date (YYYY-MM-DD).") % {"value": value},
                    "holidays.absent",
                ) from error
        self.absent_days = sorted({d.isoformat() for d in parsed})
        if self.hours_worked is not None and not (0 <= Decimal(self.hours_worked) <= 24):
            raise HolidayError.on(
                "hours_worked",
                _("Hours worked on a holiday are between 0 and 24."),
                "holidays.hours",
            )

    @property
    def absences(self) -> frozenset[dt.date]:
        return frozenset(dt.date.fromisoformat(str(v)) for v in self.absent_days or [])
