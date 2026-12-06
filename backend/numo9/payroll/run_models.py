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

``PayRun`` (N-02-T04) — one payroll:

- ``year`` / ``sequence`` → ``number`` ``2026-25``: the pay date's year and the run's number in it
  (allocated under a row lock on the organisation; unique);
- ``schedule`` (required for a regular run), ``run_type`` — regular, or off-cycle (bonus,
  termination, correction, N-02-T12), or reversal (``reverses`` = the run it negates, N-02-T11);
  ``tax_method`` — periodic, or the T4127 bonus method N-04 uses for lump sums;
- ``period_start`` / ``period_end`` / ``pay_date`` (the payroll journal's date);
- ``status`` — draft → calculated → submitted → approved → posted → paid, voided by a reversal
  (the state machine is ``numo9.payroll.runs``, N-02-T05); ``stale`` — edited since the last
  calculation;
- totals summed from the lines (``recompute_totals``): ``gross``, ``benefits``,
  ``employee_deductions``, ``employer_contributions``, ``net``; ``approval_amount`` = gross +
  employer cost (what the approver's limit must cover);
- who and when per step (``calculated_*``, ``submitted_*``, ``approved_*`` + ``approval_limit``,
  ``posted_*``, ``paid_at``, ``voided_at``), ``journal`` (one-to-one: a journal belongs to one
  run) and ``posting_key`` (the idempotency key, unique per organisation).

**One regular run per schedule and period** among runs that aren't voided (partial unique
constraint); off-cycle runs never take a period. A posted or paid run always has its journal.

``PayRunLine`` — one worker in a run; ``PayRunItem`` — its earnings, deductions, taxable
benefits, statutory deductions and employer contributions (their docstrings).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any, ClassVar

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import RangeOperators
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.orgsettings.validators import Province
from numo9.people.models import DateRange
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


# ---- pay runs (N-02-T04) ------------------------------------------------------------------------

MONEY_DIGITS = 18
MONEY_PLACES = 2
ZERO = Decimal("0.00")


def _person_field(label: Any) -> Any:
    return models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=label,
    )


def money_field(label: Any) -> Any:
    """A money column (18 digits, 2 places, 0.00 by default)."""
    return models.DecimalField(
        label, max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, default=ZERO
    )


class PayRunType(models.TextChoices):
    REGULAR = "regular", _("Regular")
    BONUS = "bonus", _("Bonus")
    TERMINATION = "termination", _("Termination")
    CORRECTION = "correction", _("Correction")
    REVERSAL = "reversal", _("Reversal")


#: Off-cycle run types (N-02-T12): they never use up a regular pay period.
OFF_CYCLE_TYPES: frozenset[str] = frozenset(
    {PayRunType.BONUS, PayRunType.TERMINATION, PayRunType.CORRECTION}
)


class PayRunStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    CALCULATED = "calculated", _("Calculated")
    SUBMITTED = "submitted", _("Submitted")
    APPROVED = "approved", _("Approved")
    POSTED = "posted", _("Posted")
    PAID = "paid", _("Paid")
    VOIDED = "voided", _("Voided")


#: Statuses whose run has its payroll journal in the ledger.
POSTED_STATUSES: frozenset[str] = frozenset({PayRunStatus.POSTED, PayRunStatus.PAID})


class TaxMethod(models.TextChoices):
    """How income tax is withheld (N-04): per period, or the T4127 bonus method for lump sums."""

    PERIODIC = "periodic", _("Periodic (per pay period)")
    BONUS = "bonus", _("Bonus method (lump sum)")


class PayBasis(models.TextChoices):
    SALARY = "salary", _("Salary")
    HOURLY = "hourly", _("Hourly")
    NONE = "none", _("No regular pay")


class PayItemKind(models.TextChoices):
    """What a pay-run item is (N-02-T04). N-03 adds the item type catalogue; ``code`` stays the
    stable key the GL mapping (N-02-T09) and the statutory engine (N-04) read."""

    EARNING = "earning", _("Earning")
    DEDUCTION = "deduction", _("Deduction")
    BENEFIT = "benefit", _("Taxable benefit")
    STATUTORY = "statutory", _("Statutory deduction")
    EMPLOYER = "employer", _("Employer contribution")
    #: A non-taxable reimbursement (N-03): paid with the net pay, never part of gross pay.
    REIMBURSEMENT = "reimbursement", _("Reimbursement")


class PayRun(AuditedModel, OrgOwnedModel):
    """One payroll of the organisation (module docstring)."""

    #: Recalculated figures and workflow bookkeeping: transitions are audited as events of their
    #: own (``payroll.payrun.<transition>``, ``numo9.payroll.audit``, N-02-T20), so saves of
    #: these fields add nothing to the generic diff.
    audit_exclude: ClassVar[frozenset[str]] = frozenset(
        {
            "gross",
            "benefits",
            "employee_deductions",
            "employer_contributions",
            "net",
            "stale",
            "status",
            "calculated_at",
            "calculated_by",
            "submitted_at",
            "submitted_by",
            "approved_at",
            "approved_by",
            "approval_limit",
            "posted_at",
            "posted_by",
            "journal",
            "posting_key",
            "paid_at",
            "voided_at",
            "constants_snapshot",
        }
    )

    year = models.PositiveSmallIntegerField(_("year"), editable=False)
    sequence = models.PositiveIntegerField(_("number in the year"), editable=False)
    schedule = models.ForeignKey(
        PaySchedule,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="runs",
        verbose_name=_("pay schedule"),
    )
    run_type = models.CharField(
        _("run type"), max_length=12, choices=PayRunType.choices, default=PayRunType.REGULAR
    )
    status = models.CharField(
        _("status"), max_length=12, choices=PayRunStatus.choices, default=PayRunStatus.DRAFT
    )
    tax_method = models.CharField(
        _("income tax method"),
        max_length=10,
        choices=TaxMethod.choices,
        default=TaxMethod.PERIODIC,
    )
    period_start = models.DateField(_("period start"))
    period_end = models.DateField(_("period end"))
    pay_date = models.DateField(_("pay date"))
    note = models.CharField(_("note"), max_length=500, blank=True)
    stale = models.BooleanField(
        _("needs recalculation"),
        default=False,
        help_text=_("Something changed after the last calculation."),
    )
    reverses = models.OneToOneField(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reversal",
        verbose_name=_("reverses"),
    )
    gross = money_field(_("gross pay"))
    benefits = money_field(_("taxable benefits"))
    employee_deductions = money_field(_("employee deductions"))
    employer_contributions = money_field(_("employer contributions"))
    net = money_field(_("net pay"))
    calculated_at = models.DateTimeField(_("calculated at"), null=True, blank=True)
    calculated_by = _person_field(_("calculated by"))
    submitted_at = models.DateTimeField(_("submitted at"), null=True, blank=True)
    submitted_by = _person_field(_("submitted by"))
    approved_at = models.DateTimeField(_("approved at"), null=True, blank=True)
    approved_by = _person_field(_("approved by"))
    approval_limit = models.DecimalField(
        _("approver's limit"), max_digits=18, decimal_places=2, null=True, blank=True
    )
    posted_at = models.DateTimeField(_("posted at"), null=True, blank=True)
    posted_by = _person_field(_("posted by"))
    journal = models.OneToOneField(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="pay_run",
        verbose_name=_("payroll journal"),
    )
    posting_key = models.CharField(_("idempotency key"), max_length=120, blank=True)
    paid_at = models.DateTimeField(_("paid at"), null=True, blank=True)
    voided_at = models.DateTimeField(_("voided at"), null=True, blank=True)
    constants_snapshot = models.JSONField(
        _("constants snapshot"),
        default=dict,
        blank=True,
        db_default=models.Value({}, models.JSONField()),
        help_text=_(
            "The payroll editions and statutory figures the last calculation used, per province "
            "(N-01-T04)."
        ),
    )

    class Meta:
        ordering = ("-pay_date", "-year", "-sequence")
        verbose_name = _("pay run")
        verbose_name_plural = _("pay runs")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "year", "sequence"), name="payroll_run_number_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(run_type__in=PayRunType.values),
                name="payroll_run_type_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=PayRunStatus.values),
                name="payroll_run_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(tax_method__in=TaxMethod.values),
                name="payroll_run_tax_method_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(period_end__gte=models.F("period_start")),
                name="payroll_run_period_window",
            ),
            models.CheckConstraint(
                condition=~models.Q(run_type=PayRunType.REGULAR) | models.Q(schedule__isnull=False),
                name="payroll_run_regular_has_schedule",
            ),
            # A reversal run names the run it reverses; no other run does.
            models.CheckConstraint(
                condition=models.Q(run_type=PayRunType.REVERSAL, reverses__isnull=False)
                | (~models.Q(run_type=PayRunType.REVERSAL) & models.Q(reverses__isnull=True)),
                name="payroll_run_reversal_link",
            ),
            models.CheckConstraint(
                condition=~models.Q(status__in=sorted(POSTED_STATUSES))
                | models.Q(journal__isnull=False),
                name="payroll_run_posted_has_journal",
            ),
            # One regular run per schedule and period (a voided one makes room for a new one).
            models.UniqueConstraint(
                fields=("schedule", "period_start", "period_end"),
                condition=models.Q(run_type=PayRunType.REGULAR, deleted_at__isnull=True)
                & ~models.Q(status=PayRunStatus.VOIDED),
                name="payroll_run_one_regular_per_period",
            ),
            # The posting's idempotency key: one run, one journal, whatever retries.
            models.UniqueConstraint(
                fields=("organisation", "posting_key"),
                condition=~models.Q(posting_key=""),
                name="payroll_run_posting_key_unique",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "status"), name="payroll_run_org_status"),
            models.Index(fields=("organisation", "pay_date"), name="payroll_run_org_pay_date"),
        ]

    def __str__(self) -> str:
        return str(_("Pay run %(number)s") % {"number": self.number})

    @property
    def number(self) -> str:
        """``2026-25`` — the pay date's year and the run's number in it (gap-52 search)."""
        if not self.year:
            return ""
        return f"{self.year}-{self.sequence:02d}"

    @property
    def is_off_cycle(self) -> bool:
        return self.run_type in OFF_CYCLE_TYPES

    @property
    def approval_amount(self) -> Decimal:
        """What the approver's limit must cover: gross pay + employer cost (N-02 rules) — as a
        size, so a correction run that takes money back is approved like one that pays it."""
        return abs(Decimal(self.gross) + Decimal(self.employer_contributions))

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}
        if self.period_start and self.period_end and self.period_end < self.period_start:
            errors.setdefault("period_end", []).append(
                ValidationError(
                    _("The period can't end before it starts."), code="payroll.run.period"
                )
            )
        if self.run_type == PayRunType.REGULAR and self.schedule_id is None:
            errors.setdefault("schedule", []).append(
                ValidationError(
                    _("A regular pay run belongs to a pay schedule."),
                    code="payroll.run.schedule_required",
                )
            )
        if errors:
            raise PayRunError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self._state.adding and not self.sequence:
            self._allocate_number()
        super().save(*args, **kwargs)

    def _allocate_number(self) -> None:
        """The next number in the pay date's year, under a row lock on the organisation."""
        from django.db import transaction

        from numo9.tenancy.models import Organisation

        if not transaction.get_connection().in_atomic_block:
            raise RuntimeError("Create pay runs inside a transaction (numbers are allocated).")
        Organisation.objects.select_for_update().filter(pk=self.organisation_id).first()
        self.year = self.pay_date.year
        highest = (
            PayRun._base_manager.filter(organisation_id=self.organisation_id, year=self.year)
            .aggregate(models.Max("sequence"))
            .get("sequence__max")
        )
        self.sequence = (highest or 0) + 1

    def recompute_totals(self) -> None:
        """Sum the lines' figures into the run (does not save)."""
        sums = self.lines.aggregate(
            gross=models.Sum("gross"),
            benefits=models.Sum("benefits"),
            employee_deductions=models.Sum("employee_deductions"),
            employer_contributions=models.Sum("employer_contributions"),
            net=models.Sum("net"),
        )
        for field, value in sums.items():
            setattr(self, field, value if value is not None else ZERO)


class PayRunError(ValidationError):
    """A refused pay-run change: ``{field: [error]}`` with ``payroll.run.…`` codes."""


class PayRunLine(OrgOwnedModel):
    """One worker in a pay run (N-02-T04).

    - ``worker`` — PROTECT: a worker with pay-run lines is archived, never deleted;
    - snapshots taken when the line is added, so a later change to the worker never rewrites a
      run: ``province`` (of employment on the pay date: tax tables, QPP / QPIP), ``department``
      and ``tracking`` (the cost centre the journal lines carry, M-02-T07);
    - ``pay_basis`` / ``rate`` (annual salary or hourly rate) / ``hours``, and the pro-rating
      ``days_paid`` of ``days_in_period`` (calendar days employed in the period, N-02-T07);
    - figures summed from its items (``recompute``): ``gross`` (earnings), ``benefits`` (taxable,
      non-cash), ``employee_deductions`` (deductions + statutory), ``employer_contributions``
      and ``net`` = gross − employee deductions + reimbursements (N-03: non-taxable, paid with
      the net pay);
    - ``bases`` — the taxable / pensionable / insurable bases worked out at calculation
      (``numo9.payroll.benefits``, N-03-T08) for N-04 and the slips;
    - ``trace`` — the statutory calculation (N-04 ``CalcResult.as_dict``: inputs, results and the
      formula trace) for "Explain this deduction".

    Lines aren't audited one by one: the run's transition events are their record.
    """

    run = models.ForeignKey(
        PayRun, on_delete=models.CASCADE, related_name="lines", verbose_name=_("pay run")
    )
    worker = models.ForeignKey(
        "people.Worker",
        on_delete=models.PROTECT,
        related_name="pay_run_lines",
        verbose_name=_("employee"),
    )
    province = models.CharField(_("province of employment"), max_length=2, blank=True)
    department = models.ForeignKey(
        "people.Department",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("department"),
    )
    tracking = models.JSONField(_("tracking"), default=dict, blank=True)
    pay_basis = models.CharField(
        _("pay basis"), max_length=8, choices=PayBasis.choices, default=PayBasis.NONE
    )
    rate = models.DecimalField(_("rate"), max_digits=14, decimal_places=4, null=True, blank=True)
    hours = models.DecimalField(_("hours"), max_digits=8, decimal_places=2, default=ZERO)
    days_in_period = models.PositiveSmallIntegerField(_("days in the period"), default=0)
    days_paid = models.PositiveSmallIntegerField(_("days paid"), default=0)
    gross = money_field(_("gross pay"))
    benefits = money_field(_("taxable benefits"))
    employee_deductions = money_field(_("employee deductions"))
    employer_contributions = money_field(_("employer contributions"))
    net = money_field(_("net pay"))
    bases = models.JSONField(
        _("taxable, pensionable and insurable bases"),
        default=dict,
        blank=True,
        db_default=models.Value({}, models.JSONField()),
        help_text=_("Worked out at calculation from each item's treatment (N-03)."),
    )
    trace = models.JSONField(
        _("calculation trace"),
        default=dict,
        blank=True,
        db_default=models.Value({}, models.JSONField()),
        help_text=_(
            "The statutory calculation of the line: results and every formula variable (N-04)."
        ),
    )

    class Meta:
        ordering = ("run", "id")
        verbose_name = _("pay run line")
        verbose_name_plural = _("pay run lines")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=("run", "worker"), name="payroll_line_one_per_worker"),
            models.CheckConstraint(
                condition=models.Q(pay_basis__in=PayBasis.values),
                name="payroll_line_pay_basis_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(days_paid__lte=models.F("days_in_period")),
                name="payroll_line_days_paid_in_period",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.run} · {self.worker}"

    @property
    def run_public_id(self) -> Any:
        """The run's public id (the line's URL carries both: N-04-T24 explain)."""
        return self.run.public_id

    def recompute(self) -> None:
        """Sum the items into the line's figures (does not save)."""
        totals = dict.fromkeys(PayItemKind.values, ZERO)
        for kind, amount in self.items.values_list("kind", "amount"):
            totals[kind] += Decimal(amount)
        self.gross = totals[PayItemKind.EARNING]
        self.benefits = totals[PayItemKind.BENEFIT]
        self.employee_deductions = totals[PayItemKind.DEDUCTION] + totals[PayItemKind.STATUTORY]
        self.employer_contributions = totals[PayItemKind.EMPLOYER]
        # Reimbursements (N-03) are paid with the net pay but aren't gross pay.
        self.net = self.gross - self.employee_deductions + totals[PayItemKind.REIMBURSEMENT]


class PayRunItem(OrgOwnedModel):
    """One earning, deduction, taxable benefit, statutory deduction or employer contribution of
    a line (N-02-T04).

    - ``kind`` — ``PayItemKind``; ``code`` — the stable key (``salary``, ``hourly``,
      ``overtime``, ``bonus``, ``cpp``, ``cpp2``, ``ei``, ``qpp``, ``qpip``, ``income_tax``,
      ``cpp_employer``, ``ei_employer``…): the GL mapping (N-02-T09) and the statutory engine
      (N-04) read it; ``item_type`` — the N-03 ``PayItemType`` it comes from (its treatment
      flags and slip boxes), empty for N-02's generated regular pay and statutory items;
      ``source`` — the worker's ``WorkerPayItem`` it was generated from (N-03-T07);
    - ``quantity`` × ``rate`` when it has them (hours × hourly rate), ``amount`` always (signed:
      a correction run may carry negative amounts);
    - ``account`` — an explicit GL account (an N-03 item type's) that wins over the mapping;
    - ``manual`` — typed by a person (one-off earnings, deductions): recalculation keeps it;
      generated items (population, statutory calculation) are replaced.
    """

    line = models.ForeignKey(
        PayRunLine, on_delete=models.CASCADE, related_name="items", verbose_name=_("line")
    )
    kind = models.CharField(_("kind"), max_length=16, choices=PayItemKind.choices)
    code = models.SlugField(_("code"), max_length=40)
    item_type = models.ForeignKey(
        "payroll.PayItemType",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="run_items",
        verbose_name=_("pay item type"),
    )
    source = models.ForeignKey(
        "payroll.WorkerPayItem",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="run_items",
        verbose_name=_("from the pay item"),
    )
    description = models.CharField(_("description"), max_length=200, blank=True)
    quantity = models.DecimalField(
        _("quantity"), max_digits=12, decimal_places=2, null=True, blank=True
    )
    rate = models.DecimalField(_("rate"), max_digits=14, decimal_places=4, null=True, blank=True)
    amount = money_field(_("amount"))
    account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("account"),
    )
    manual = models.BooleanField(_("entered by a person"), default=False)
    sort = models.PositiveSmallIntegerField(_("order"), default=0)

    class Meta:
        ordering = ("line", "sort", "id")
        verbose_name = _("pay run item")
        verbose_name_plural = _("pay run items")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(kind__in=PayItemKind.values), name="payroll_item_kind_valid"
            ),
            models.CheckConstraint(condition=~models.Q(code=""), name="payroll_item_code_required"),
        ]

    def __str__(self) -> str:
        return f"{self.code} {self.amount}"


# ---- worker pay (N-02-T07) -----------------------------------------------------------------------


class WorkerPay(AuditedModel, OrgOwnedModel):
    """How a worker is paid from ``effective_from`` to ``effective_to`` (both included; empty =
    still in force) — the "Job & pay" data runs are populated from (N-02-T07):

    - ``schedule`` — the pay schedule whose regular runs include the worker;
    - ``pay_basis`` — salary (``annual_salary``) or hourly (``hourly_rate`` and
      ``hours_per_period``, the hours a full period pays before timesheets, J-02, replace them);
    - rows of a worker never overlap (GiST exclusion); a raise is a new row from its day, so the
      audit log keeps the old → new rate (gap-37).

    A run uses the row in force on the last day the worker is employed in its period.
    """

    worker = models.ForeignKey(
        "people.Worker",
        on_delete=models.PROTECT,
        related_name="pay_setups",
        verbose_name=_("employee"),
    )
    schedule = models.ForeignKey(
        PaySchedule,
        on_delete=models.PROTECT,
        related_name="workers",
        verbose_name=_("pay schedule"),
    )
    pay_basis = models.CharField(
        _("pay basis"), max_length=8, choices=PayBasis.choices, default=PayBasis.SALARY
    )
    annual_salary = models.DecimalField(
        _("annual salary"), max_digits=14, decimal_places=2, null=True, blank=True
    )
    hourly_rate = models.DecimalField(
        _("hourly rate"), max_digits=10, decimal_places=4, null=True, blank=True
    )
    hours_per_period = models.DecimalField(
        _("hours per pay period"), max_digits=8, decimal_places=2, null=True, blank=True
    )
    effective_from = models.DateField(_("effective from"))
    effective_to = models.DateField(_("effective to"), null=True, blank=True)

    class Meta:
        ordering = ("worker", "effective_from")
        verbose_name = _("worker pay")
        verbose_name_plural = _("worker pay")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F("effective_from")),
                name="payroll_workerpay_window",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    pay_basis=PayBasis.SALARY, annual_salary__isnull=False, annual_salary__gte=0
                )
                | models.Q(
                    pay_basis=PayBasis.HOURLY, hourly_rate__isnull=False, hourly_rate__gte=0
                ),
                name="payroll_workerpay_amount_for_basis",
            ),
            ExclusionConstraint(
                name="payroll_workerpay_no_overlap",
                index_type="GIST",
                expressions=[
                    ("worker", RangeOperators.EQUAL),
                    (
                        DateRange("effective_from", "effective_to", models.Value("[]")),
                        RangeOperators.OVERLAPS,
                    ),
                ],
                condition=models.Q(deleted_at__isnull=True),
                violation_error_code="payroll.worker_pay.overlap",
                violation_error_message=_(
                    "The employee already has pay set up for some of these days."
                ),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.worker} · {self.get_pay_basis_display()}"

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str) -> None:
            errors.setdefault(field, []).append(ValidationError(message, code=code))

        if self.pay_basis == PayBasis.SALARY and (
            self.annual_salary is None or self.annual_salary < 0
        ):
            refuse("annual_salary", _("Enter the annual salary."), "payroll.worker_pay.salary")
        if self.pay_basis == PayBasis.HOURLY and (self.hourly_rate is None or self.hourly_rate < 0):
            refuse("hourly_rate", _("Enter the hourly rate."), "payroll.worker_pay.rate")
        if self.pay_basis == PayBasis.NONE:
            refuse("pay_basis", _("Choose salary or hourly."), "payroll.worker_pay.basis")
        if self.effective_to and self.effective_from and self.effective_to < self.effective_from:
            refuse(
                "effective_to", _("The end can't be before the start."), "payroll.worker_pay.window"
            )
        if errors:
            raise PayRunError(errors)


# ---- approval history (N-02-T08) ----------------------------------------------------------------


class ApprovalAction(models.TextChoices):
    SUBMITTED = "submitted", _("Submitted for approval")
    APPROVED = "approved", _("Approved")
    ROUTED = "routed", _("Sent to the next approver")
    SENT_BACK = "sent_back", _("Sent back")


class PayRunApproval(OrgOwnedModel):
    """One step of a run's approval (N-02-T08), append-only: who did what, for which amount,
    with which limit; ``approvers`` — the people the step named (those who may approve the
    amount, for a submission or a routing: ``[{"id", "name", "limit"}]``); ``reason`` for a send
    back. Never edited: a correction is the next step."""

    run = models.ForeignKey(
        PayRun, on_delete=models.CASCADE, related_name="approvals", verbose_name=_("pay run")
    )
    action = models.CharField(_("action"), max_length=10, choices=ApprovalAction.choices)
    actor = _person_field(_("by"))
    amount = money_field(_("approval amount"))
    limit = models.DecimalField(
        _("their limit"), max_digits=18, decimal_places=2, null=True, blank=True
    )
    approvers = models.JSONField(_("approvers named"), default=list, blank=True)
    reason = models.TextField(_("reason"), blank=True)
    #: The practice the person acted for (N-10-T04): practice staff working in the organisation
    #: through its practice assignment; empty for the organisation's own people.
    practice = models.ForeignKey(
        "tenancy.Practice",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("on behalf of practice"),
    )

    class Meta:
        ordering = ("run", "created_at", "id")
        verbose_name = _("pay run approval step")
        verbose_name_plural = _("pay run approval steps")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(action__in=ApprovalAction.values),
                name="payroll_approval_action_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.run} · {self.get_action_display()}"


# ---- GL mapping (N-02-T09) ----------------------------------------------------------------------


class GLPurpose(models.TextChoices):
    """What a payroll journal line is for; each maps to one account (``PayrollGLMap``)."""

    GROSS_WAGES = "gross_wages", _("Gross wages expense")
    EMPLOYER_CONTRIBUTIONS = "employer_contributions", _("Employer contributions expense")
    CPP_PAYABLE = "cpp_payable", _("CPP payable")
    QPP_PAYABLE = "qpp_payable", _("QPP payable")
    EI_PAYABLE = "ei_payable", _("EI payable")
    QPIP_PAYABLE = "qpip_payable", _("QPIP payable")
    INCOME_TAX_PAYABLE = "income_tax_payable", _("Income tax withheld (CRA)")
    QUEBEC_TAX_PAYABLE = "quebec_tax_payable", _("Quebec income tax withheld (Revenu Québec)")
    VACATION_PAYABLE = "vacation_payable", _("Vacation pay payable")
    WORKERS_COMP_PAYABLE = "workers_comp_payable", _("Workers' compensation payable")
    EHT_PAYABLE = "eht_payable", _("Employer health tax payable")
    DEDUCTIONS_PAYABLE = "deductions_payable", _("Other deductions payable")
    NET_PAY_CLEARING = "net_pay_clearing", _("Net pay clearing or bank")


#: Purposes mapped to an expense account, optionally per department.
EXPENSE_PURPOSES: frozenset[str] = frozenset(
    {GLPurpose.GROSS_WAGES, GLPurpose.EMPLOYER_CONTRIBUTIONS}
)


class PayrollGLMap(AuditedModel, OrgOwnedModel):
    """The account a payroll journal line of ``purpose`` posts to (N-02-T09).

    - expense purposes (gross wages, employer contributions) may be mapped **per department**
      (``department``; empty = every department without its own row);
    - each liability control account (CPP, QPP, EI, QPIP, income tax, Quebec tax, vacation pay,
      workers' compensation, EHT, other deductions) and the net pay clearing account (a payroll
      liability or a bank account) have one row, without department.

    Unmapped purposes fall back to the chart's system accounts (``numo9.payroll.glmap``).
    """

    purpose = models.CharField(_("for"), max_length=24, choices=GLPurpose.choices)
    department = models.ForeignKey(
        "people.Department",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("department"),
    )
    account = models.ForeignKey(
        "ledger.Account", on_delete=models.PROTECT, related_name="+", verbose_name=_("account")
    )

    class Meta:
        ordering = ("purpose", "department", "id")
        verbose_name = _("payroll GL mapping")
        verbose_name_plural = _("payroll GL mappings")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(purpose__in=GLPurpose.values),
                name="payroll_glmap_purpose_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(department__isnull=True)
                | models.Q(purpose__in=sorted(EXPENSE_PURPOSES)),
                name="payroll_glmap_department_for_expenses",
            ),
            models.UniqueConstraint(
                fields=("organisation", "purpose", "department"),
                condition=models.Q(deleted_at__isnull=True, department__isnull=False),
                name="payroll_glmap_one_per_department",
            ),
            models.UniqueConstraint(
                fields=("organisation", "purpose"),
                condition=models.Q(deleted_at__isnull=True, department__isnull=True),
                name="payroll_glmap_one_default",
            ),
        ]

    def __str__(self) -> str:
        where = f" ({self.department})" if self.department_id else ""
        return f"{self.get_purpose_display()}{where} → {self.account}"

    def clean(self) -> None:
        from numo9.ledger.models import AccountStatus, AccountSubtype, AccountType

        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str, **params: Any) -> None:
            errors.setdefault(field, []).append(
                ValidationError(message, code=code, params=params or None)
            )

        if self.department_id is not None and self.purpose not in EXPENSE_PURPOSES:
            refuse(
                "department",
                _("Only expense accounts are mapped per department."),
                "payroll.glmap.department",
            )
        account = self.account if self.account_id else None
        if account is not None:
            if account.organisation_id != self.organisation_id:
                refuse("account", _("Choose one of this organisation's accounts."), "invalid")
            elif account.status != AccountStatus.ACTIVE:
                refuse(
                    "account",
                    _("%(account)s is archived: choose an active account."),
                    "payroll.glmap.archived",
                    account=str(account),
                )
            elif self.purpose in EXPENSE_PURPOSES and account.type != AccountType.EXPENSE:
                refuse(
                    "account",
                    _("%(purpose)s posts to an expense account; %(account)s isn't one."),
                    "payroll.glmap.account_type",
                    purpose=self.get_purpose_display(),
                    account=str(account),
                )
            elif self.purpose == GLPurpose.NET_PAY_CLEARING and not (
                account.type == AccountType.LIABILITY or account.subtype == AccountSubtype.BANK
            ):
                refuse(
                    "account",
                    _("Net pay posts to a liability (clearing) or a bank account."),
                    "payroll.glmap.account_type",
                )
            elif (
                self.purpose not in EXPENSE_PURPOSES
                and self.purpose != GLPurpose.NET_PAY_CLEARING
                and account.type != AccountType.LIABILITY
            ):
                refuse(
                    "account",
                    _("%(purpose)s posts to a liability account; %(account)s isn't one."),
                    "payroll.glmap.account_type",
                    purpose=self.get_purpose_display(),
                    account=str(account),
                )
        duplicates = PayrollGLMap.objects.filter(
            organisation_id=self.organisation_id,
            purpose=self.purpose,
            department_id=self.department_id,
            deleted_at__isnull=True,
        ).exclude(pk=self.pk)
        if duplicates.exists():
            refuse(
                "purpose",
                _("%(purpose)s is already mapped for this department."),
                "payroll.glmap.duplicate",
                purpose=self.get_purpose_display(),
            )
        if errors:
            raise PayRunError(errors)
