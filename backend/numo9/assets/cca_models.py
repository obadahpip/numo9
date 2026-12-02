"""The CCA claim (I-03): UCC pools per class and tax year.

Imported by ``numo9.assets.models`` (Django finds the models there); kept in their own module so
the register's models and the tax book evolve separately, like the depreciation runs.

``CCAPool`` (I-03-T03) — one line of the CCA schedule (Schedule 8): an organisation's undepreciated
capital cost (UCC) of one CCA class for one tax year (org-owned, audited, row-level security).
Tax years are named by the calendar year they end in (``numo9.assets.tax_year``). **One live pool
per organisation, tax year and class** (``assets_ccapool_one_per_class``). The class is its number
as the CRA writes it (``8``, ``10.1``): a pool continues across the class's versions (a rate change
is a new ``CCAClass`` row, never a new pool).

- ``opening_ucc`` — the UCC at the start of the year: the previous year's ``closing_ucc``
  (``opening_source`` *rolled*), or entered at conversion for the first year Numo9 keeps
  (*entered*, I-03-T06);
- ``additions`` / ``dispositions`` — capital cost added in the year and the proceeds (lesser of
  proceeds and capital cost) taken out; ``adjustments`` — the half-year rule / AII adjustment to
  the UCC the rate applies to (negative for the half-year rule, positive for AII);
- ``max_cca`` — the most CCA the class allows this year; ``claim`` — what the accountant claims,
  0 ≤ claim ≤ max_cca (a database rule);
- ``closing_ucc`` — the UCC carried to the next year; ``recapture`` / ``terminal_loss`` — income
  or deduction when the class goes negative / is empty with UCC left at the year end.

The figures are **stored**: additions, dispositions, adjustments, max CCA, closing UCC, recapture
and terminal loss are computed by the aggregation and calculation services of I-03-T05 and
I-03-T07 … T10, T16 (built after I-05 disposals); until then they are entered (conversion,
fixtures) and every reader — the schedule, the impact panel, the posting, the export — reads the
stored values, so those services slot in by writing the same columns.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

from .models import CCA_CLASS_NO_PATTERN, AssetsError, cca_sort_key
from .run_models import MONEY_DIGITS, MONEY_PLACES, money_field

ZERO = Decimal("0.00")


class OpeningSource(models.TextChoices):
    ROLLED = "rolled", _("Previous year's closing UCC")
    ENTERED = "entered", _("Entered at conversion")


def signed_money(label: Any) -> Any:
    """A money column that may be negative (UCC before recapture, adjustments)."""
    return models.DecimalField(
        label, max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, default=Decimal("0.00")
    )


class CCAPool(AuditedModel, OrgOwnedModel):
    """A class's UCC pool for a tax year (module docstring)."""

    audit_exclude: ClassVar[frozenset[str]] = frozenset({"sort_key"})

    tax_year = models.PositiveSmallIntegerField(_("tax year"))
    class_no = models.CharField(_("CCA class"), max_length=5)
    sort_key = models.PositiveIntegerField(_("sort key"), default=0, editable=False)
    opening_ucc = signed_money(_("opening UCC"))
    opening_source = models.CharField(
        _("opening UCC from"),
        max_length=8,
        choices=OpeningSource.choices,
        default=OpeningSource.ROLLED,
    )
    additions = money_field(_("additions"))
    dispositions = money_field(_("dispositions"))
    adjustments = signed_money(_("half-year / AII adjustment"))
    max_cca = money_field(_("maximum CCA"))
    claim = money_field(_("CCA claimed"))
    closing_ucc = signed_money(_("closing UCC"))
    recapture = money_field(_("recapture"))
    terminal_loss = money_field(_("terminal loss"))

    class Meta:
        ordering = ("tax_year", "sort_key", "class_no")
        verbose_name = _("CCA pool")
        verbose_name_plural = _("CCA pools")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "tax_year", "class_no"),
                condition=models.Q(deleted_at__isnull=True),
                name="assets_ccapool_one_per_class",
            ),
            models.CheckConstraint(
                condition=models.Q(class_no__regex=CCA_CLASS_NO_PATTERN),
                name="assets_ccapool_class_no_format",
            ),
            models.CheckConstraint(
                condition=models.Q(tax_year__gte=1900, tax_year__lte=2999),
                name="assets_ccapool_tax_year_range",
            ),
            models.CheckConstraint(
                condition=models.Q(opening_source__in=OpeningSource.values),
                name="assets_ccapool_opening_source_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    additions__gte=0,
                    dispositions__gte=0,
                    max_cca__gte=0,
                    recapture__gte=0,
                    terminal_loss__gte=0,
                ),
                name="assets_ccapool_amounts_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(claim__gte=0, claim__lte=models.F("max_cca")),
                name="assets_ccapool_claim_within_max",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "tax_year"), name="assets_ccapool_year_idx"),
        ]

    def __str__(self) -> str:
        return self.audit_label()

    def audit_label(self) -> str:
        return str(
            _("CCA class %(class_no)s, tax year %(year)s")
            % {"class_no": self.class_no, "year": self.tax_year}
        )

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.class_no = (self.class_no or "").strip()
        self.sort_key = cca_sort_key(self.class_no) if self.class_no else 0
        super().save(*args, **kwargs)

    def clean(self) -> None:
        import re

        super().clean()
        if not re.match(CCA_CLASS_NO_PATTERN, (self.class_no or "").strip()):
            raise AssetsError.on(
                "class_no",
                _("Enter the class number as the CRA writes it, e.g. 8 or 10.1."),
                "tax.cca.class_no",
            )
        if (
            self.claim is not None
            and self.max_cca is not None
            and not 0 <= Decimal(self.claim) <= Decimal(self.max_cca)
        ):
            raise AssetsError.on(
                "claim",
                _("Claim between 0.00 and the class's maximum CCA, %(max)s.")
                % {"max": f"{Decimal(self.max_cca):,.2f}"},
                "tax.cca.claim_range",
            )

    @property
    def ucc_before_cca(self) -> Decimal:
        """Opening + additions − dispositions (the UCC the claim comes out of)."""
        return (
            Decimal(self.opening_ucc) + Decimal(self.additions) - Decimal(self.dispositions)
        ).quantize(Decimal("0.01"))

    @property
    def unclaimed(self) -> Decimal:
        return Decimal(self.max_cca) - Decimal(self.claim)


__all__ = ["CCAPool", "OpeningSource"]
