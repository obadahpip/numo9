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
"""

from __future__ import annotations

import datetime as dt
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
