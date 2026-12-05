"""Leave management (M-03).

``ProvincialLeaveRule`` (M-03-T02) — an employment-standards **minimum** entitlement of one
jurisdiction (the 13 provinces and territories, and federal for federally regulated employers
under the *Canada Labour Code*) for one leave type, from a number of years of service, effective-
dated. Platform data (the same for every organisation; tenancy allow-list), seeded from
``data/provincial_leave_rules.json`` and confirmed by the client (phase plan §1.5 — the seed is
flagged ``client_confirmed = False``).

- vacation: ``weeks`` of vacation time and ``vacation_pct`` vacation pay (% of gross wages), e.g.
  Ontario 2 weeks / 4 % from 0 years, 3 weeks / 6 % from 5 years;
- other leave (sick, bereavement, family responsibility, personal): ``days`` per year, of which
  ``paid_days`` are paid.

The rule that applies to an employee is the one with the **highest service threshold not above
their years of service**, in force on the day (``rule_for``). Versions of the same (jurisdiction,
type, threshold) never overlap in time (``leave_rule_no_overlap``).
"""

from __future__ import annotations

import datetime as dt
from typing import Any, ClassVar

from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateRangeField, RangeOperators
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

FEDERAL = "FED"


class Jurisdiction(models.TextChoices):
    """Where an employment-standards rule comes from (Canada Post province codes + federal)."""

    FED = FEDERAL, _("Federal (Canada Labour Code)")
    AB = "AB", _("Alberta")
    BC = "BC", _("British Columbia")
    MB = "MB", _("Manitoba")
    NB = "NB", _("New Brunswick")
    NL = "NL", _("Newfoundland and Labrador")
    NS = "NS", _("Nova Scotia")
    NT = "NT", _("Northwest Territories")
    NU = "NU", _("Nunavut")
    ON = "ON", _("Ontario")
    PE = "PE", _("Prince Edward Island")
    QC = "QC", _("Quebec")
    SK = "SK", _("Saskatchewan")
    YT = "YT", _("Yukon")


class LeaveType(models.TextChoices):
    """Canadian terms (gap 31): "vacation", never "annual leave"."""

    VACATION = "vacation", _("Vacation")
    SICK = "sick", _("Sick leave")
    PERSONAL = "personal", _("Personal leave")
    BEREAVEMENT = "bereavement", _("Bereavement leave")
    FAMILY_RESPONSIBILITY = "family_responsibility", _("Family responsibility leave")
    UNPAID = "unpaid", _("Unpaid leave")
    STATUTORY = "statutory", _("Statutory holiday")


class LeaveError(ValidationError):
    """A refused leave change: ``{field: [error]}`` with stable ``leave.…`` codes."""

    @classmethod
    def on(cls, field: str, message: Any, code: str) -> LeaveError:
        return cls({field: ValidationError(message, code=code)})


class DateRange(models.Func):
    """``daterange(from, to, '[]')`` — a rule's days; both ends inclusive, null = open."""

    function = "DATERANGE"
    output_field = DateRangeField()


class ProvincialLeaveRuleQuerySet(models.QuerySet["ProvincialLeaveRule"]):
    def on(self, day: dt.date) -> ProvincialLeaveRuleQuerySet:
        """The rule versions in force on ``day``."""
        return self.filter(effective_from__lte=day).filter(
            models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=day)
        )


class ProvincialLeaveRule(models.Model):
    """An employment-standards minimum entitlement (module docstring)."""

    jurisdiction = models.CharField(_("jurisdiction"), max_length=3, choices=Jurisdiction.choices)
    leave_type = models.CharField(_("leave type"), max_length=24, choices=LeaveType.choices)
    service_years = models.PositiveSmallIntegerField(
        _("from years of service"),
        default=0,
        help_text=_("The rule applies from this many completed years of service."),
    )
    weeks = models.DecimalField(
        _("weeks of vacation"), max_digits=4, decimal_places=2, null=True, blank=True
    )
    vacation_pct = models.DecimalField(
        _("vacation pay (%)"),
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        help_text=_("Vacation pay as a percentage of gross wages, e.g. 4.00."),
    )
    days = models.DecimalField(
        _("days per year"), max_digits=5, decimal_places=2, null=True, blank=True
    )
    paid_days = models.DecimalField(
        _("paid days"), max_digits=5, decimal_places=2, null=True, blank=True
    )
    effective_from = models.DateField(_("effective from"))
    effective_to = models.DateField(_("effective to"), null=True, blank=True)
    source = models.CharField(
        _("source"), max_length=300, help_text=_("The statute or official page the rule is from.")
    )
    note = models.CharField(_("note"), max_length=500, blank=True)
    client_confirmed = models.BooleanField(
        _("confirmed by the client"),
        default=False,
        help_text=_("Seeded rules stay unconfirmed until the client confirms them."),
    )

    objects: ClassVar[Any] = ProvincialLeaveRuleQuerySet.as_manager()

    class Meta:
        ordering = ("jurisdiction", "leave_type", "service_years", "effective_from")
        verbose_name = _("provincial leave rule")
        verbose_name_plural = _("provincial leave rules")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("jurisdiction", "leave_type", "service_years", "effective_from"),
                name="leave_rule_unique_start",
            ),
            models.CheckConstraint(
                condition=models.Q(jurisdiction__in=Jurisdiction.values),
                name="leave_rule_jurisdiction_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(leave_type__in=LeaveType.values),
                name="leave_rule_type_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F("effective_from")),
                name="leave_rule_dates_ordered",
            ),
            models.CheckConstraint(
                condition=models.Q(vacation_pct__isnull=True)
                | models.Q(vacation_pct__gte=0, vacation_pct__lte=100),
                name="leave_rule_pct_range",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(leave_type="vacation", weeks__isnull=False, vacation_pct__isnull=False)
                    | (~models.Q(leave_type="vacation") & models.Q(days__isnull=False))
                ),
                name="leave_rule_entitlement_given",
            ),
            models.CheckConstraint(
                condition=models.Q(paid_days__isnull=True)
                | models.Q(days__isnull=False, paid_days__lte=models.F("days")),
                name="leave_rule_paid_within_days",
            ),
            # PostgreSQL only (btree_gist): PostgresOnlyAddConstraint in the migration.
            ExclusionConstraint(
                name="leave_rule_no_overlap",
                index_type="GIST",
                expressions=[
                    ("jurisdiction", RangeOperators.EQUAL),
                    ("leave_type", RangeOperators.EQUAL),
                    ("service_years", RangeOperators.EQUAL),
                    (
                        DateRange("effective_from", "effective_to", models.Value("[]")),
                        RangeOperators.OVERLAPS,
                    ),
                ],
                violation_error_code="leave.rule.overlap",
                violation_error_message=_(
                    "Another version of this leave rule is already in force on some of these days."
                ),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.jurisdiction} {self.leave_type} from {self.service_years} y"

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.clean()
        super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise LeaveError.on(
                "effective_to", _("A rule can't end before it starts."), "leave.rule.dates"
            )
        if self.leave_type == LeaveType.VACATION:
            if self.weeks is None or self.vacation_pct is None:
                raise LeaveError.on(
                    "weeks",
                    _(
                        "A vacation rule needs its weeks of vacation and its vacation pay "
                        "percentage."
                    ),
                    "leave.rule.vacation",
                )
        elif self.days is None:
            raise LeaveError.on(
                "days", _("Give the days per year of this leave."), "leave.rule.days"
            )
        if self.paid_days is not None and (self.days is None or self.paid_days > self.days):
            raise LeaveError.on(
                "paid_days",
                _("Paid days can't be more than the days per year."),
                "leave.rule.paid_days",
            )

    @property
    def is_paid(self) -> bool:
        return self.leave_type == LeaveType.VACATION or bool(self.paid_days)


def rule_for(
    jurisdiction: str, leave_type: str, years_of_service: int, on: dt.date
) -> ProvincialLeaveRule | None:
    """The rule an employee with ``years_of_service`` completed years gets on ``on``: the highest
    service threshold not above it, among the versions in force that day."""
    return (
        ProvincialLeaveRule.objects.on(on)
        .filter(
            jurisdiction=jurisdiction,
            leave_type=leave_type,
            service_years__lte=max(years_of_service, 0),
        )
        .order_by("-service_years")
        .first()
    )
