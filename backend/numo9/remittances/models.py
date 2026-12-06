"""Source-deduction remittances (N-07). Organisation data unless said otherwise.

``RemitterProfile`` (N-07-T02) — how often the organisation remits its source deductions (CPP,
CPP2, EI, income tax) to the CRA, from ``effective_from`` to ``effective_to`` (both included;
empty = still in force):

- ``registration`` — the **RP payroll program account** it remits under (A-05 tax registrations,
  ``TaxRegistration`` of type ``rp``, the organisation's own);
- ``remitter_type`` — regular (monthly), quarterly, accelerated threshold 1 or threshold 2: what
  the CRA assigned (it is printed on the PD7A remittance voucher);
- ``amwa`` / ``amwa_year`` — the average monthly withholding amount and the year the CRA based the
  type on (reference only: the CRA decides the type, Numo9 doesn't);
- ``note``.

**One profile in force per date** in an organisation (database exclusion constraint, code
``remittances.profile.overlap``): the remittances of a pay date are computed by one remitter type
for one RP account. (An organisation remitting under two RP accounts at once — RP0001 and RP0002
for two payroll groups — is a later extension: the profile is then chosen per pay schedule.)
A remitter-type change (normally on 1 January, when the CRA reassesses the AMWA) ends the profile
in force the day before and starts a new one (``numo9.remittances.profiles``). Changes are audited
(A-04); a profile is ended or archived, never deleted.

``RemittanceRule`` (N-07-T03, **platform data**, the same for every organisation) — the remitting
periods and due dates of each remitter type, as data (seeded from the CRA's T4001 Employers'
Guide, chapter 8; editable by the Platform Owner, effective-dated). One row per **segment** of a
month (or quarter):

- ``remitter_type`` + ``sequence``; ``months`` — 1 (the segment repeats every month) or 3 (one
  period per calendar quarter, quarterly remitters); ``start_day`` / ``end_day`` — the segment's
  days in the month (``end_day`` empty = the month's last day);
- the due date: ``due_kind`` ``day_of_month`` — ``due_day`` of the month ``due_months_after``
  months after the month the period ends (regular: the 15th of the next month; accelerated
  threshold 1: the 25th of the same month for the 1st–15th, the 10th of the next month for the
  16th–end), or ``working_days_after`` — the ``due_working_days``-th working day after the period
  ends (threshold 2: the 3rd working day after the 7th, 14th, 21st and month end);
- ``effective_from`` / ``effective_to``, ``source``, ``note``, ``client_confirmed`` (seeded rules
  stay unconfirmed until the client confirms them, phase plan §1.5).

``Remittance`` (N-07-T05) — what the organisation owes the CRA for one remitting period of its
remitter profile (aggregation: ``numo9.remittances.aggregation``):

- ``profile`` / ``registration`` (the RP account) / ``remitter_type`` (snapshot) / ``agency``
  (``cra``, or ``rq`` — the Revenu Québec remittance of the same period, N-07-T06);
- ``period_start`` / ``period_end``, ``nominal_due_date`` / ``due_date`` (after the business-day
  roll) and ``holidays_checked``;
- the components — ``cpp_employee`` / ``cpp_employer``, ``cpp2_employee`` / ``cpp2_employer``,
  ``ei_employee`` / ``ei_employer``, ``income_tax`` (federal + provincial) — and ``amount``, their
  sum: the liability postings of every posted run whose **pay date** is in the period;
  ``rq_amount`` — the Québec amounts of those runs (QPP, QPIP, Québec tax…), owed to Revenu Québec,
  **not** part of this remittance; ``gross_payroll``, ``employee_count`` (in the last pay period)
  and ``run_count`` for the PD7A-style summary;
- the Revenu Québec components (``agency = rq`` rows only, ``RQ_COMPONENT_FIELDS``, N-07-T06) —
  ``qpp_employee`` / ``qpp_employer``, ``qpp2_employee`` / ``qpp2_employer``, ``qpip_employee`` /
  ``qpip_employer``, ``quebec_tax`` and ``hsf`` (the employer's Health Services Fund
  contribution); an RQ row's ``amount`` is their sum;
- ``status`` (open → due → paid / overdue, N-07-T08), ``paid_amount`` (N-07-T09);
- ``recalculated_after_payment`` — a run posted (or reversed) into the period after money was paid
  changed the amount (edge case of the N-07 card: an off-cycle run in a closed period adds to it,
  recalculated with a flag); ``calculated_at``.

One remittance per agency, RP account and period start (unique among live rows).

``RemittancePayment`` (N-07-T09 / T10) — money paid against a remittance: by Numo9's tax payments
(G-09, Phase 4: ``method = g09``, the CRA confirmation number) or recorded by a person until then
(``manual``, their reference): bank account, amount, payment date, the payment journal (Dr each
liability / Cr the bank) and how it was split over the liabilities (``allocation``). One payment
per confirmation per remittance — the hook is idempotent (``numo9.remittances.payments``).

``rule_set(remitter_type, day)`` returns the segments in force on ``day``, checked to cover the
month without gaps or overlaps (``RemittanceRuleError``, code ``remittances.rule.set``).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any, ClassVar

from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import RangeOperators
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.people.models import DateRange
from numo9.tenancy.models import OrgOwnedModel


class RemitterType(models.TextChoices):
    """The CRA remitter types (T4001 Employers' Guide, chapter 8)."""

    REGULAR = "regular", _("Regular (monthly)")
    QUARTERLY = "quarterly", _("Quarterly")
    ACCELERATED_1 = "accelerated_1", _("Accelerated — threshold 1")
    ACCELERATED_2 = "accelerated_2", _("Accelerated — threshold 2")


class RemittanceError(ValidationError):
    """A refused remittance change: ``{field: [error]}`` with ``remittances.…`` codes."""


class RemitterProfile(AuditedModel, OrgOwnedModel):
    """The organisation's remitter type for an RP account over a date range (module docstring)."""

    registration = models.ForeignKey(
        "orgsettings.TaxRegistration",
        on_delete=models.PROTECT,
        related_name="remitter_profiles",
        verbose_name=_("RP program account"),
    )
    remitter_type = models.CharField(
        _("remitter type"), max_length=16, choices=RemitterType.choices
    )
    effective_from = models.DateField(_("effective from"))
    effective_to = models.DateField(_("effective to"), null=True, blank=True)
    amwa = models.DecimalField(
        _("average monthly withholding amount (AMWA)"),
        max_digits=14,
        decimal_places=2,
        null=True,
        blank=True,
        help_text=_("The AMWA the CRA based the remitter type on (for reference)."),
    )
    amwa_year = models.PositiveSmallIntegerField(_("AMWA year"), null=True, blank=True)
    note = models.CharField(_("note"), max_length=500, blank=True)

    class Meta:
        ordering = ("-effective_from", "id")
        verbose_name = _("remitter profile")
        verbose_name_plural = _("remitter profiles")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(remitter_type__in=RemitterType.values),
                name="remittances_profile_type_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F("effective_from")),
                name="remittances_profile_period_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(amwa__isnull=True) | models.Q(amwa__gte=0),
                name="remittances_profile_amwa_positive",
            ),
            ExclusionConstraint(
                name="remittances_profile_no_overlap",
                index_type="GIST",
                expressions=[
                    ("organisation", RangeOperators.EQUAL),
                    (
                        DateRange("effective_from", "effective_to", models.Value("[]")),
                        RangeOperators.OVERLAPS,
                    ),
                ],
                condition=models.Q(deleted_at__isnull=True),
                violation_error_code="remittances.profile.overlap",
                violation_error_message=_(
                    "Another remitter profile is in force for some of these days."
                ),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_remitter_type_display()} · {self.effective_from.isoformat()}"

    def audit_label(self) -> str:
        return str(self)

    def covers(self, day: dt.date) -> bool:
        return self.effective_from <= day and (
            self.effective_to is None or day <= self.effective_to
        )

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str, **params: Any) -> None:
            errors.setdefault(field, []).append(
                ValidationError(message, code=code, params=params or None)
            )

        from numo9.orgsettings.models import RegistrationType

        self.note = (self.note or "").strip()
        if self.remitter_type not in RemitterType.values:
            refuse(
                "remitter_type",
                _("Choose regular, quarterly, accelerated threshold 1 or threshold 2."),
                "remittances.profile.type",
            )
        registration = self.registration if self.registration_id else None
        if registration is None:
            refuse(
                "registration",
                _("Choose the RP payroll program account you remit under."),
                "remittances.profile.registration",
            )
        elif (
            registration.type != RegistrationType.RP
            or registration.organisation_id != self.organisation_id
            or registration.deleted_at is not None
        ):
            refuse(
                "registration",
                _(
                    "%(registration)s isn't a payroll program account (RP) of this organisation. "
                    "Add the RP account in Settings › Tax registrations first."
                ),
                "remittances.profile.registration",
                registration=str(registration),
            )
        if self.effective_from and self.effective_to and self.effective_to < self.effective_from:
            refuse(
                "effective_to",
                _("The end date is before the start date."),
                "remittances.profile.period",
            )
        if (
            registration is not None
            and self.effective_from
            and registration.effective_from
            and self.effective_from < registration.effective_from
        ):
            refuse(
                "effective_from",
                _("The RP account %(registration)s starts on %(date)s: start the profile then."),
                "remittances.profile.before_registration",
                registration=registration.display_number,
                date=registration.effective_from.isoformat(),
            )
        if not errors and self.effective_from:
            self._check_start(refuse)
        if not errors and self.effective_from and self._overlapping().exists():
            refuse(
                "effective_from",
                _(
                    "Another remitter profile is in force for some of these days. End it the day "
                    "before this one starts (Change remitter type does it for you)."
                ),
                "remittances.profile.overlap",
            )
        if errors:
            raise RemittanceError(errors)

    def _check_start(self, refuse: Any) -> None:
        """A profile starts on the first day of a remitting period of its type (N-07-T04):
        quarterly on 1 January / April / July / October, accelerated threshold 1 on the 1st or
        16th, threshold 2 on the 1st, 8th, 15th or 22nd, regular on the 1st."""
        from .schedule import period_containing

        try:
            period = period_containing(self.remitter_type, self.effective_from)
        except RemittanceRuleError as error:
            refuse("remitter_type", error.message % (error.params or {}), error.code)
            return
        if period.start != self.effective_from:
            refuse(
                "effective_from",
                _(
                    "A %(type)s remitter starts on the first day of a remitting period: "
                    "%(start)s, not %(date)s."
                ),
                "remittances.profile.start_boundary",
                type=str(RemitterType(self.remitter_type).label).lower(),
                start=period.start.isoformat(),
                date=self.effective_from.isoformat(),
            )

    def _overlapping(self) -> models.QuerySet[RemitterProfile]:
        others = RemitterProfile._base_manager.filter(
            organisation_id=self.organisation_id, deleted_at__isnull=True
        )
        if self.pk:
            others = others.exclude(pk=self.pk)
        others = others.filter(
            models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=self.effective_from)
        )
        if self.effective_to is not None:
            others = others.filter(effective_from__lte=self.effective_to)
        return others


# ---- remittance rules (N-07-T03, platform data) ------------------------------------------------


class DueKind(models.TextChoices):
    DAY_OF_MONTH = "day_of_month", _("A day of the month")
    WORKING_DAYS_AFTER = "working_days_after", _("Working days after the period")


class RemittanceRuleError(ValidationError):
    """A refused or inconsistent remittance rule (``remittances.rule.…`` codes)."""


class RemittanceRule(models.Model):
    """One remitting-period segment of a remitter type and its due-date rule (module docstring)."""

    remitter_type = models.CharField(
        _("remitter type"), max_length=16, choices=RemitterType.choices
    )
    sequence = models.PositiveSmallIntegerField(_("segment"))
    months = models.PositiveSmallIntegerField(
        _("months per period"), default=1, help_text=_("1, or 3 for one period per quarter.")
    )
    start_day = models.PositiveSmallIntegerField(_("first day"))
    end_day = models.PositiveSmallIntegerField(
        _("last day"), null=True, blank=True, help_text=_("Empty: the last day of the month.")
    )
    due_kind = models.CharField(_("due date rule"), max_length=20, choices=DueKind.choices)
    due_months_after = models.PositiveSmallIntegerField(
        _("months after the period"), null=True, blank=True
    )
    due_day = models.PositiveSmallIntegerField(_("due day of the month"), null=True, blank=True)
    due_working_days = models.PositiveSmallIntegerField(
        _("working days after the period"), null=True, blank=True
    )
    effective_from = models.DateField(_("effective from"))
    effective_to = models.DateField(_("effective to"), null=True, blank=True)
    source = models.CharField(_("source"), max_length=300)
    note = models.CharField(_("note"), max_length=500, blank=True)
    client_confirmed = models.BooleanField(
        _("confirmed by the client"),
        default=False,
        help_text=_("Seeded rules stay unconfirmed until the client confirms them."),
    )
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ("remitter_type", "effective_from", "sequence")
        verbose_name = _("remittance rule")
        verbose_name_plural = _("remittance rules")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("remitter_type", "sequence", "effective_from"),
                name="remittances_rule_unique_segment",
            ),
            models.CheckConstraint(
                condition=models.Q(remitter_type__in=RemitterType.values),
                name="remittances_rule_type_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(due_kind__in=DueKind.values),
                name="remittances_rule_due_kind_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(months__in=(1, 3)), name="remittances_rule_months_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(start_day__gte=1, start_day__lte=28),
                name="remittances_rule_start_day",
            ),
            models.CheckConstraint(
                condition=models.Q(end_day__isnull=True)
                | models.Q(end_day__gte=models.F("start_day"), end_day__lte=28),
                name="remittances_rule_end_day",
            ),
            # A quarterly (3-month) period is whole months.
            models.CheckConstraint(
                condition=models.Q(months=1) | models.Q(start_day=1, end_day__isnull=True),
                name="remittances_rule_quarter_whole_months",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    due_kind=DueKind.DAY_OF_MONTH,
                    due_day__gte=1,
                    due_day__lte=31,
                    due_months_after__lte=3,
                    due_working_days__isnull=True,
                )
                | models.Q(
                    due_kind=DueKind.WORKING_DAYS_AFTER,
                    due_working_days__gte=1,
                    due_working_days__lte=20,
                    due_day__isnull=True,
                    due_months_after__isnull=True,
                ),
                name="remittances_rule_due_fields",
            ),
            models.CheckConstraint(
                condition=models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F("effective_from")),
                name="remittances_rule_period_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.remitter_type} #{self.sequence} ({self.effective_from.isoformat()})"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if kwargs.get("update_fields") is None:
            self.clean()
        super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()

        def refuse(field: str, message: Any, code: str) -> None:
            raise RemittanceRuleError({field: [ValidationError(message, code=code)]})

        if self.remitter_type not in RemitterType.values:
            refuse(
                "remitter_type",
                _("Choose regular, quarterly, accelerated threshold 1 or threshold 2."),
                "remittances.rule.type",
            )
        if self.months not in (1, 3) or (
            self.months == 3 and (self.start_day != 1 or self.end_day is not None)
        ):
            refuse(
                "months",
                _("A period is 1 month (or part of it), or a whole calendar quarter (3 months)."),
                "remittances.rule.months",
            )
        if not 1 <= (self.start_day or 0) <= 28 or (
            self.end_day is not None and not self.start_day <= self.end_day <= 28
        ):
            refuse(
                "end_day",
                _("Segments run from day 1–28 to a later day up to the 28th, or to month end."),
                "remittances.rule.days",
            )
        if self.due_kind == DueKind.DAY_OF_MONTH:
            if self.due_day is None or self.due_months_after is None or self.due_working_days:
                refuse(
                    "due_day",
                    _("Give the due day and how many months after the period it is."),
                    "remittances.rule.due",
                )
        elif self.due_kind == DueKind.WORKING_DAYS_AFTER:
            if not self.due_working_days or self.due_day is not None:
                refuse(
                    "due_working_days",
                    _("Give how many working days after the period the remittance is due."),
                    "remittances.rule.due",
                )
        else:
            refuse("due_kind", _("Choose a due date rule."), "remittances.rule.due")


def rule_set(remitter_type: str, day: dt.date) -> list[RemittanceRule]:
    """The segments of ``remitter_type`` in force on ``day``, ordered; they must cover the month
    (or quarter) from day 1 to month end without gaps or overlaps."""
    rules = list(
        RemittanceRule.objects.filter(remitter_type=remitter_type, effective_from__lte=day)
        .exclude(effective_to__lt=day)
        .order_by("start_day", "sequence")
    )
    latest = max((r.effective_from for r in rules), default=None)
    rules = [r for r in rules if r.effective_from == latest]
    expected = 1
    for index, rule in enumerate(rules):
        last = index == len(rules) - 1
        if (
            rule.start_day != expected
            or (rule.end_day is None) != last
            or len({r.months for r in rules}) != 1
        ):
            rules = []
            break
        expected = (rule.end_day or 0) + 1
    if not rules:
        raise RemittanceRuleError(
            _(
                "The remittance rules for %(type)s on %(date)s are missing or don't cover the "
                "whole month. The Platform Owner must fix them in the console."
            ),
            code="remittances.rule.set",
            params={"type": str(RemitterType(remitter_type).label), "date": day.isoformat()},
        )
    return rules


# ---- remittances (N-07-T05) ----------------------------------------------------------------------


def money(label: Any) -> Any:
    """A money column (18 digits, 2 places, 0.00 by default)."""
    return models.DecimalField(label, max_digits=18, decimal_places=2, default=Decimal("0.00"))


def rq_money(label: Any) -> Any:
    """A Revenu Québec money column (N-07-T06): also 0.00 in the database for existing rows."""
    return models.DecimalField(
        label,
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
        db_default=Decimal("0.00"),
    )


class Agency(models.TextChoices):
    CRA = "cra", _("Canada Revenue Agency")
    RQ = "rq", _("Revenu Québec")


class RemittanceStatus(models.TextChoices):
    OPEN = "open", _("Open")
    DUE = "due", _("Due")
    OVERDUE = "overdue", _("Overdue")
    PAID = "paid", _("Paid")


#: The CRA components of a remittance, in PD7A order.
COMPONENT_FIELDS: tuple[str, ...] = (
    "cpp_employee",
    "cpp_employer",
    "cpp2_employee",
    "cpp2_employer",
    "ei_employee",
    "ei_employer",
    "income_tax",
)
#: The Revenu Québec components of an ``rq`` remittance (N-07-T06), in TPZ-1015.R order.
RQ_COMPONENT_FIELDS: tuple[str, ...] = (
    "qpp_employee",
    "qpp_employer",
    "qpp2_employee",
    "qpp2_employer",
    "qpip_employee",
    "qpip_employer",
    "quebec_tax",
    "hsf",
)
#: agency → its component fields.
AGENCY_FIELDS: dict[str, tuple[str, ...]] = {
    "cra": COMPONENT_FIELDS,
    "rq": RQ_COMPONENT_FIELDS,
}


class Remittance(AuditedModel, OrgOwnedModel):
    """One remitting period's source deductions owed to the CRA or Revenu Québec (docstring)."""

    #: Recomputed figures and the status: recalculations and transitions are audited as events of
    #: their own (``remittances.remittance.<event>``), not as field diffs.
    audit_exclude: ClassVar[frozenset[str]] = frozenset(
        {
            *COMPONENT_FIELDS,
            *RQ_COMPONENT_FIELDS,
            "amount",
            "rq_amount",
            "gross_payroll",
            "employee_count",
            "run_count",
            "calculated_at",
            "status",
            "paid_amount",
            "recalculated_after_payment",
        }
    )

    profile = models.ForeignKey(
        RemitterProfile,
        on_delete=models.PROTECT,
        related_name="remittances",
        verbose_name=_("remitter profile"),
    )
    registration = models.ForeignKey(
        "orgsettings.TaxRegistration",
        on_delete=models.PROTECT,
        related_name="remittances",
        verbose_name=_("RP program account"),
    )
    agency = models.CharField(_("agency"), max_length=3, choices=Agency.choices, default=Agency.CRA)
    remitter_type = models.CharField(
        _("remitter type"), max_length=16, choices=RemitterType.choices
    )
    period_start = models.DateField(_("period start"))
    period_end = models.DateField(_("period end"))
    nominal_due_date = models.DateField(_("due date before adjustment"))
    due_date = models.DateField(_("due date"))
    holidays_checked = models.BooleanField(_("holidays checked"), default=True)
    status = models.CharField(
        _("status"),
        max_length=8,
        choices=RemittanceStatus.choices,
        default=RemittanceStatus.OPEN,
    )
    cpp_employee = money(_("CPP — employee"))
    cpp_employer = money(_("CPP — employer"))
    cpp2_employee = money(_("CPP2 — employee"))
    cpp2_employer = money(_("CPP2 — employer"))
    ei_employee = money(_("EI — employee"))
    ei_employer = money(_("EI — employer"))
    income_tax = money(_("income tax"))
    qpp_employee = rq_money(_("QPP — employee"))
    qpp_employer = rq_money(_("QPP — employer"))
    qpp2_employee = rq_money(_("QPP2 — employee"))
    qpp2_employer = rq_money(_("QPP2 — employer"))
    qpip_employee = rq_money(_("QPIP — employee"))
    qpip_employer = rq_money(_("QPIP — employer"))
    quebec_tax = rq_money(_("Québec income tax"))
    hsf = rq_money(_("Health Services Fund"))
    amount = money(_("remittance amount"))
    rq_amount = money(_("owed to Revenu Québec"))
    gross_payroll = money(_("gross payroll"))
    employee_count = models.PositiveIntegerField(_("employees in the last pay period"), default=0)
    run_count = models.PositiveIntegerField(_("pay runs"), default=0)
    paid_amount = money(_("paid"))
    recalculated_after_payment = models.BooleanField(_("recalculated after payment"), default=False)
    calculated_at = models.DateTimeField(_("calculated at"), null=True, blank=True)

    class Meta:
        ordering = ("-period_start", "id")
        verbose_name = _("remittance")
        verbose_name_plural = _("remittances")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "agency", "registration", "period_start"),
                condition=models.Q(deleted_at__isnull=True),
                name="remittances_remittance_one_per_period",
            ),
            models.CheckConstraint(
                condition=models.Q(agency__in=Agency.values),
                name="remittances_remittance_agency_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=RemittanceStatus.values),
                name="remittances_remittance_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(remitter_type__in=RemitterType.values),
                name="remittances_remittance_type_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(period_end__gte=models.F("period_start")),
                name="remittances_remittance_period_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(due_date__gte=models.F("nominal_due_date"))
                & models.Q(nominal_due_date__gt=models.F("period_end")),
                name="remittances_remittance_due_after_period",
            ),
            models.CheckConstraint(
                condition=models.Q(paid_amount__gte=0), name="remittances_remittance_paid_positive"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "due_date"), name="remittances_org_due_date"),
            models.Index(fields=("organisation", "status"), name="remittances_org_status"),
        ]

    def __str__(self) -> str:
        return str(
            _("Remittance %(start)s – %(end)s")
            % {"start": self.period_start.isoformat(), "end": self.period_end.isoformat()}
        )

    def audit_label(self) -> str:
        return str(self)

    @property
    def balance(self) -> Decimal:
        """Still to remit (never negative)."""
        return max(Decimal(self.amount) - Decimal(self.paid_amount), Decimal("0.00"))


class RemittanceReminder(OrgOwnedModel):
    """One remittance reminder sent (N-07-T08): 7, 3 and 1 days before the due date and the
    overdue notice (0). Unique per remittance and milestone, so the job is idempotent: running it
    twice, or late, never sends a milestone twice."""

    MILESTONES = (7, 3, 1, 0)

    remittance = models.ForeignKey(
        Remittance,
        on_delete=models.PROTECT,
        related_name="reminders",
        verbose_name=_("remittance"),
    )
    milestone = models.PositiveSmallIntegerField(_("days before the due date"))
    sent_at = models.DateTimeField(_("sent at"), auto_now_add=True)
    recipients = models.PositiveSmallIntegerField(_("recipients"), default=0)

    class Meta:
        ordering = ("remittance", "-milestone")
        verbose_name = _("remittance reminder")
        verbose_name_plural = _("remittance reminders")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("remittance", "milestone"), name="remittances_reminder_once"
            ),
            models.CheckConstraint(
                condition=models.Q(milestone__in=(7, 3, 1, 0)),
                name="remittances_reminder_milestone",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.remittance} · {self.milestone} d"


class PaymentMethod(models.TextChoices):
    G09 = "g09", _("Paid from Numo9 (tax payments)")
    MANUAL = "manual", _("Recorded manually")


class RemittancePayment(AuditedModel, OrgOwnedModel):
    """A payment of a remittance (module docstring)."""

    remittance = models.ForeignKey(
        Remittance, on_delete=models.PROTECT, related_name="payments", verbose_name=_("remittance")
    )
    method = models.CharField(_("method"), max_length=8, choices=PaymentMethod.choices)
    confirmation = models.CharField(_("confirmation or reference"), max_length=100)
    bank_account = models.ForeignKey(
        "banking.BankAccount",
        on_delete=models.PROTECT,
        related_name="remittance_payments",
        verbose_name=_("paid from"),
    )
    amount = money(_("amount"))
    paid_on = models.DateField(_("payment date"))
    journal = models.OneToOneField(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        related_name="remittance_payment",
        verbose_name=_("payment journal"),
    )
    allocation = models.JSONField(_("split over the liabilities"), default=dict, blank=True)
    idempotency_key = models.CharField(_("idempotency key"), max_length=120, blank=True)

    class Meta:
        ordering = ("remittance", "paid_on", "id")
        verbose_name = _("remittance payment")
        verbose_name_plural = _("remittance payments")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("remittance", "confirmation"),
                condition=models.Q(deleted_at__isnull=True),
                name="remittances_payment_once_per_confirmation",
            ),
            models.UniqueConstraint(
                fields=("organisation", "idempotency_key"),
                condition=~models.Q(idempotency_key=""),
                name="remittances_payment_key_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(method__in=PaymentMethod.values),
                name="remittances_payment_method_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="remittances_payment_amount_positive"
            ),
            models.CheckConstraint(
                condition=~models.Q(confirmation=""), name="remittances_payment_confirmation"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.confirmation} · {self.amount}"

    def audit_label(self) -> str:
        return str(self)
