"""Fixed assets & CCA (I-01): the data model of the asset register.

``CCAClass`` (I-01-T02) — a capital cost allowance class of Schedule II of the Income Tax
Regulations, as **platform data**: the same rows for every organisation (``tenancy.checks``
allow-list), effective-dated so a class whose rate, cost cap or availability changes is a new row,
never an edit of the old one. Seeded by ``seed_cca_classes`` (I-01-T03).

- ``class_no`` — the class number as the CRA writes it (``8``, ``10.1``, ``14.1``); with
  ``effective_from`` it is unique (one version of a class starts on a given day);
- ``description`` — what the class holds, in English (the picker's example text);
- ``rate`` — the CCA rate in percent (20.00 for Class 8). Required for declining-balance
  classes; empty for a straight-line class whose term comes from the asset (Class 13 —
  leasehold improvements over the lease);
- ``method`` — declining balance or straight-line (``DepreciationMethod``);
- ``half_year_rule`` — the class's default for the half-year rule (Reg. 1100(2)): on, except for
  classes flagged exempt; the asset may override it;
- ``aii_eligible`` — property of the class can get the Accelerated Investment Incentive;
- ``immediate_expensing_eligible`` — property of the class can be designated immediate expensing
  property (classes 1 to 6, 14.1, 17, 47, 49 and 51 are excluded);
- ``cost_cap`` — the prescribed cost limit before sales tax (Class 10.1 passenger vehicles,
  Class 54 zero-emission vehicles); empty when the class has none;
- ``effective_from`` / ``effective_to`` — first and **last** day of acquisition the row applies
  to (``effective_to`` empty = still in force). ``CCAClass.objects.on(day)`` and
  ``class_on(class_no, day)`` answer "which version applies on this day".
"""

from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal
from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

#: A CCA class number: one or two digits, optionally a dot and one or two digits (``10.1``).
CCA_CLASS_NO_PATTERN = r"^[0-9]{1,2}(\.[0-9]{1,2})?$"
MONEY_DIGITS = 18
MONEY_PLACES = 2


class AssetsError(ValidationError):
    """A refused change to a fixed-asset record: ``{field: [error]}``, each error with a stable
    code (``assets.…``)."""

    @classmethod
    def on(cls, field: str, message: Any, code: str) -> AssetsError:
        return cls({field: ValidationError(message, code=code)})


class DepreciationMethod(models.TextChoices):
    """How an amount is written off: a fixed share of the remaining balance each year (declining
    balance) or an equal amount over a term (straight-line). Used by CCA classes (tax book) and
    by assets and asset types (accounting book)."""

    DECLINING_BALANCE = "db", _("Declining balance")
    STRAIGHT_LINE = "sl", _("Straight-line")


def cca_sort_key(class_no: str) -> int:
    """``8`` → 800, ``10.1`` → 1001, ``14.1`` → 1401: classes in the CRA's numeric order."""
    major, _dot, minor = (class_no or "0").partition(".")
    try:
        return int(major) * 100 + (int(minor) if minor else 0)
    except ValueError:
        return 0


class CCAClassQuerySet(models.QuerySet["CCAClass"]):
    def on(self, day: dt.date) -> CCAClassQuerySet:
        """The class versions in force on ``day`` (one per class number)."""
        return self.filter(effective_from__lte=day).filter(
            models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=day)
        )


class CCAClass(models.Model):
    """A Schedule II capital cost allowance class, effective-dated (module docstring)."""

    class_no = models.CharField(_("class"), max_length=5)
    description = models.CharField(_("description"), max_length=300)
    rate = models.DecimalField(
        _("rate (%)"),
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        help_text=_("The CCA rate in percent; empty for a straight-line class over a term."),
    )
    method = models.CharField(
        _("method"),
        max_length=2,
        choices=DepreciationMethod.choices,
        default=DepreciationMethod.DECLINING_BALANCE,
    )
    half_year_rule = models.BooleanField(_("half-year rule"), default=True)
    aii_eligible = models.BooleanField(_("AII eligible"), default=True)
    immediate_expensing_eligible = models.BooleanField(
        _("immediate expensing eligible"), default=True
    )
    cost_cap = models.DecimalField(
        _("cost limit"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        null=True,
        blank=True,
        help_text=_("The prescribed cost limit before sales tax (e.g. Class 10.1)."),
    )
    effective_from = models.DateField(_("effective from"))
    effective_to = models.DateField(_("effective to"), null=True, blank=True)
    sort_key = models.PositiveIntegerField(_("order"), default=0, editable=False)

    objects: ClassVar[Any] = CCAClassQuerySet.as_manager()

    class Meta:
        ordering = ("sort_key", "effective_from")
        verbose_name = _("CCA class")
        verbose_name_plural = _("CCA classes")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("class_no", "effective_from"), name="assets_ccaclass_unique_start"
            ),
            models.CheckConstraint(
                condition=models.Q(class_no__regex=CCA_CLASS_NO_PATTERN),
                name="assets_ccaclass_class_no_format",
            ),
            models.CheckConstraint(
                condition=models.Q(method__in=DepreciationMethod.values),
                name="assets_ccaclass_method_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(rate__isnull=True) | models.Q(rate__gt=0, rate__lte=100),
                name="assets_ccaclass_rate_range",
            ),
            models.CheckConstraint(
                condition=~models.Q(method=DepreciationMethod.DECLINING_BALANCE)
                | models.Q(rate__isnull=False),
                name="assets_ccaclass_db_needs_rate",
            ),
            models.CheckConstraint(
                condition=models.Q(cost_cap__isnull=True) | models.Q(cost_cap__gt=0),
                name="assets_ccaclass_cost_cap_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=models.F("effective_from")),
                name="assets_ccaclass_dates_ordered",
            ),
        ]

    def __str__(self) -> str:
        return self.label

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.clean()
        self.sort_key = cca_sort_key(self.class_no)
        super().save(*args, **kwargs)

    @property
    def rate_label(self) -> str:
        """``20 % declining balance``, ``straight-line over the term`` (Class 13)."""
        method = str(DepreciationMethod(self.method).label).lower()
        if self.rate is None:
            return str(_("%(method)s over the term") % {"method": method})
        rate = Decimal(self.rate).normalize()
        return f"{rate:f} % {method}"

    @property
    def label(self) -> str:
        """``Class 8 — furniture, fixtures, most equipment · 20 % declining balance``."""
        return f"{_('Class')} {self.class_no} — {self.description} · {self.rate_label}"

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str) -> None:
            errors.setdefault(field, []).append(ValidationError(message, code=code))

        self.class_no = (self.class_no or "").strip()
        self.description = " ".join((self.description or "").split())
        if not re.match(CCA_CLASS_NO_PATTERN, self.class_no):
            refuse(
                "class_no",
                _("Enter the class number as the CRA writes it, e.g. 8 or 10.1."),
                "assets.cca_class.class_no",
            )
        if not self.description:
            refuse(
                "description",
                _("Describe what the class holds."),
                "assets.cca_class.description_required",
            )
        if self.method not in DepreciationMethod.values:
            refuse(
                "method",
                _("Choose declining balance or straight-line."),
                "assets.cca_class.method",
            )
        if self.rate is not None and not Decimal(0) < Decimal(self.rate) <= Decimal(100):
            refuse("rate", _("Enter a rate above 0 % and up to 100 %."), "assets.cca_class.rate")
        elif self.rate is None and self.method == DepreciationMethod.DECLINING_BALANCE:
            refuse(
                "rate",
                _("A declining-balance class needs a rate."),
                "assets.cca_class.rate_required",
            )
        if self.cost_cap is not None and Decimal(self.cost_cap) <= 0:
            refuse("cost_cap", _("Enter a cost limit above zero."), "assets.cca_class.cost_cap")
        if self.effective_to is not None and self.effective_to < self.effective_from:
            refuse(
                "effective_to",
                _("The last day is before the first day."),
                "assets.cca_class.dates",
            )
        elif not errors.get("class_no") and self.effective_from is not None:
            overlapping = CCAClass.objects.filter(class_no=self.class_no).exclude(pk=self.pk)
            if self.effective_to is not None:
                overlapping = overlapping.filter(effective_from__lte=self.effective_to)
            overlapping = overlapping.filter(
                models.Q(effective_to__isnull=True)
                | models.Q(effective_to__gte=self.effective_from)
            )
            other = overlapping.first()
            if other is not None:
                refuse(
                    "effective_from",
                    _(
                        "Class %(class_no)s already has a version in force from %(start)s: end "
                        "it the day before this one starts."
                    )
                    % {"class_no": self.class_no, "start": other.effective_from.isoformat()},
                    "assets.cca_class.overlap",
                )
        if errors:
            raise AssetsError(errors)

    def in_force_on(self, day: dt.date) -> bool:
        return self.effective_from <= day and (
            self.effective_to is None or day <= self.effective_to
        )


def class_on(class_no: str, day: dt.date) -> CCAClass | None:
    """The version of class ``class_no`` in force on ``day`` (None when the class doesn't apply
    then — not yet created, or ended)."""
    found: CCAClass | None = (
        CCAClass.objects.on(day).filter(class_no=class_no).order_by("-effective_from").first()
    )
    return found
