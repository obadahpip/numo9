"""TD1 personal tax credits returns (M-04-T04).

``TD1Claim`` — what a worker claims on one TD1 form for one tax year: the **federal** TD1 or the
provincial / territorial one (TD1ON, TD1BC … — Quebec's is Revenu Québec's TP-1015.3), stored as
structured data, never only as a scanned form:

- ``jurisdiction`` (``FED`` or the province / territory, the payroll jurisdictions of N-12),
  ``tax_year`` and ``effective_from`` (the first pay date it applies to: 1 January of the year, or
  later when the worker hands in a new form mid-year — earlier forms stay as they were);
- ``total_claim_amount`` — the form's "total claim amount" line, with the form's ``lines``
  (``{"basic_personal": "16452.00", …}``; when given, they must add up to the total — the helper
  of M-04-T12 fills them);
- ``claim_code`` — the claim code the total maps to in the claim-code table of the payroll edition
  (N-12): ``"0"`` … ``"10"``, ``"E"`` (exempt: the worker expects income below the total claim, no
  income tax is deducted) or ``"X"`` (above the table's last range: the claim amount itself is
  used); blank until an edition for the tax year is loaded. ``claim_code_edition`` is the edition
  it was worked out with (M-04-T05);
- ``additional_tax`` — the extra tax the worker asks to have deducted on every pay;
- flags: ``multiple_employers`` (already claimed with another employer or payer → claim 0, code 0),
  ``non_resident`` (non-resident of Canada with less than 90 % of world income in Canada → claim
  0), ``exempt`` (total income for the year will be less than the total claim), ``prescribed_zone``
  (lives in a prescribed northern zone — Form TD1-IN);
- ``source`` (self-service or HR / payroll) and ``signed_on``. The signed form is an A-06 document
  attached to the claim (``numo9.people.td1.attach_signed_form``).

One live claim per worker, jurisdiction, tax year and start date (a later form starts later).
The audit log keeps every change.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation
from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.payroll.jurisdictions import FEDERAL, QUEBEC, Jurisdiction
from numo9.tenancy.models import OrgOwnedModel

TAX_YEAR_MIN = 2000
TAX_YEAR_MAX = 2100
CENT = Decimal("0.01")
#: Claim codes a TD1 can resolve to (M-04-T05): the edition's 0 … 10, exempt, beyond the table.
CODE_EXEMPT = "E"
CODE_BEYOND = "X"
CLAIM_CODES: tuple[str, ...] = (*(str(n) for n in range(11)), CODE_EXEMPT, CODE_BEYOND)


class TD1Source(models.TextChoices):
    SELF_SERVICE = "self_service", _("Self-service")
    HR = "hr", _("HR or payroll")


def form_name(jurisdiction: str) -> str:
    """``TD1`` (federal), ``TP-1015.3`` (Quebec), else ``TD1`` + the province code (``TD1ON``)."""
    if jurisdiction == FEDERAL:
        return "TD1"
    if jurisdiction == QUEBEC:
        return "TP-1015.3"
    return f"TD1{jurisdiction}"


class TD1Claim(AuditedModel, OrgOwnedModel):
    """One TD1 form of a worker for one jurisdiction and tax year (module docstring)."""

    worker = models.ForeignKey(
        "people.Worker",
        on_delete=models.PROTECT,
        related_name="td1_claims",
        verbose_name=_("worker"),
    )
    jurisdiction = models.CharField(_("jurisdiction"), max_length=3, choices=Jurisdiction.choices)
    tax_year = models.PositiveSmallIntegerField(_("tax year"))
    effective_from = models.DateField(
        _("applies from"), help_text=_("First pay date the form applies to.")
    )
    total_claim_amount = models.DecimalField(
        _("total claim amount"), max_digits=12, decimal_places=2
    )
    lines = models.JSONField(_("form lines"), default=dict, blank=True)
    claim_code = models.CharField(_("claim code"), max_length=2, blank=True)
    claim_code_edition = models.ForeignKey(
        "payroll.PayrollEdition",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("claim code worked out with"),
    )
    additional_tax = models.DecimalField(
        _("additional tax per pay"), max_digits=12, decimal_places=2, default=Decimal("0")
    )
    multiple_employers = models.BooleanField(
        _("more than one employer or payer"),
        default=False,
        help_text=_("Already claimed with another employer or payer: the claim here is 0."),
    )
    non_resident = models.BooleanField(
        _("non-resident of Canada"),
        default=False,
        help_text=_("Less than 90 per cent of world income in Canada: the claim is 0."),
    )
    exempt = models.BooleanField(
        _("income below the total claim"),
        default=False,
        help_text=_("Total income for the year will be less than the total claim: no income tax."),
    )
    prescribed_zone = models.BooleanField(
        _("lives in a prescribed zone"),
        default=False,
        help_text=_("Northern residents deduction (Form TD1-IN)."),
    )
    source = models.CharField(
        _("source"), max_length=14, choices=TD1Source.choices, default=TD1Source.HR
    )
    signed_on = models.DateField(_("signed on"), null=True, blank=True)

    class Meta:
        ordering = ("worker", "tax_year", "jurisdiction", "effective_from")
        verbose_name = _("TD1 claim")
        verbose_name_plural = _("TD1 claims")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("worker", "jurisdiction", "tax_year", "effective_from"),
                condition=models.Q(deleted_at__isnull=True),
                name="people_td1_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(jurisdiction__in=Jurisdiction.values),
                name="people_td1_jurisdiction_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(tax_year__gte=TAX_YEAR_MIN, tax_year__lte=TAX_YEAR_MAX),
                name="people_td1_tax_year_range",
            ),
            models.CheckConstraint(
                condition=models.Q(total_claim_amount__gte=0), name="people_td1_total_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(additional_tax__gte=0), name="people_td1_additional_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(claim_code__in=("", *CLAIM_CODES)),
                name="people_td1_claim_code_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(source__in=TD1Source.values), name="people_td1_source_valid"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=("worker", "tax_year", "jurisdiction"), name="people_td1_worker_year"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.worker} — {self.form_name} {self.tax_year}"

    @property
    def form_name(self) -> str:
        return form_name(self.jurisdiction)

    @property
    def zero_claim(self) -> bool:
        """Claim 0 by rule: more than one employer, or a non-resident."""
        return self.multiple_employers or self.non_resident

    def save(self, *args: Any, **kwargs: Any) -> None:
        if kwargs.get("update_fields") is None:
            self.clean()
            from .td1 import stamp_code

            stamp_code(self)  # M-04-T05: the code of the edition in force on effective_from
        super().save(*args, **kwargs)

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str, **params: Any) -> None:
            errors.setdefault(field, []).append(
                ValidationError(message, code=code, params=params or None)
            )

        if self.jurisdiction not in Jurisdiction.values:
            refuse(
                "jurisdiction",
                _("Choose the federal TD1 or a province or territory."),
                "people.td1.jurisdiction",
            )
        year = self.tax_year
        if year is None or not TAX_YEAR_MIN <= int(year) <= TAX_YEAR_MAX:
            refuse("tax_year", _("Enter the tax year of the form."), "people.td1.tax_year")
        elif self.effective_from is None:
            self.effective_from = dt.date(int(year), 1, 1)
        elif self.effective_from.year != int(year):
            refuse(
                "effective_from",
                _("The form applies from a day in %(year)s."),
                "people.td1.effective_from",
                year=year,
            )
        total = self.total_claim_amount
        if total is None or Decimal(total) < 0:
            refuse(
                "total_claim_amount",
                _("Enter the total claim amount (0 or more)."),
                "people.td1.total",
            )
        elif Decimal(total) != Decimal(total).quantize(CENT):
            refuse("total_claim_amount", _("Use dollars and cents."), "people.td1.cents")
        if self.additional_tax is None or Decimal(self.additional_tax) < 0:
            refuse(
                "additional_tax",
                _("Enter the additional tax per pay (0 or more)."),
                "people.td1.additional_tax",
            )
        if total is not None and Decimal(total) > 0 and self.zero_claim:
            refuse(
                "total_claim_amount",
                _(
                    "With more than one employer or payer, or as a non-resident, the claim on "
                    "this form is 0."
                ),
                "people.td1.zero_claim",
            )
        self._clean_lines(refuse)
        self._clean_province(refuse)
        if errors:
            raise ValidationError(errors)

    def _clean_lines(self, refuse: Any) -> None:
        if not self.lines:
            self.lines = {}
            return
        if not isinstance(self.lines, dict):
            refuse("lines", _("List the form's lines with their amounts."), "people.td1.lines")
            return
        clean: dict[str, str] = {}
        for key, value in self.lines.items():
            try:
                amount = Decimal(str(value))
            except (InvalidOperation, ValueError):
                amount = Decimal(-1)
            if not str(key).strip() or not amount.is_finite() or amount < 0:
                refuse(
                    "lines",
                    _("Line %(line)s needs an amount of 0 or more."),
                    "people.td1.line_amount",
                    line=str(key),
                )
                return
            clean[str(key).strip()] = format(amount.quantize(CENT), "f")
        self.lines = clean
        added = sum((Decimal(v) for v in clean.values()), Decimal(0))
        if self.total_claim_amount is not None and added != Decimal(self.total_claim_amount):
            refuse(
                "total_claim_amount",
                _("The lines add up to %(sum)s, not %(total)s."),
                "people.td1.total_mismatch",
                sum=format(added, "f"),
                total=format(Decimal(self.total_claim_amount), "f"),
            )

    def _clean_province(self, refuse: Any) -> None:
        """A provincial form is for a province the worker is employed in during the year."""
        if (
            self.jurisdiction not in Jurisdiction.values
            or self.jurisdiction == FEDERAL
            or self.worker_id is None
            or not self.tax_year
        ):
            return
        from .models import WorkerProvinceHistory

        year = int(self.tax_year)
        rows = WorkerProvinceHistory.objects.filter(
            worker_id=self.worker_id, effective_from__lte=dt.date(year, 12, 31)
        ).exclude(effective_to__lt=dt.date(year, 1, 1))
        provinces = set(rows.values_list("province", flat=True))
        if provinces and self.jurisdiction not in provinces:
            refuse(
                "jurisdiction",
                _("%(form)s is for %(province)s, where the worker isn't employed in %(year)s."),
                "people.td1.province",
                form=self.form_name,
                province=self.jurisdiction,
                year=year,
            )
