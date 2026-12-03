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

The figures are **stored** and **computed** from the register (``numo9.assets.cca_compute``,
I-03-T05 …): additions, dispositions, adjustments, max CCA, closing UCC, recapture and terminal
loss are written by the computation, and every reader — the schedule, the impact panel, the
posting, the export — reads the stored values. ``entered`` marks a pool whose figures were
entered as filed (a conversion's last Schedule 8; the pools that existed before the computation):
the computation leaves it alone.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

from django.conf import settings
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
    # I-03-T05: the figures were entered (a conversion's Schedule 8 as filed) and are not computed
    # from the register; pools that existed before the computation are marked entered.
    entered = models.BooleanField(_("figures entered"), default=False, db_default=False)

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


class ClaimStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    POSTED = "posted", _("Posted")
    REOPENED = "reopened", _("Reopened")


#: The moves a claim set may make (I-03-T04): post a draft, reopen a posted set, post it again.
TRANSITIONS: dict[str, frozenset[str]] = {
    ClaimStatus.DRAFT: frozenset({ClaimStatus.POSTED}),
    ClaimStatus.POSTED: frozenset({ClaimStatus.REOPENED}),
    ClaimStatus.REOPENED: frozenset({ClaimStatus.POSTED}),
}


class CCAClaimSet(AuditedModel, OrgOwnedModel):
    """The organisation's CCA claim for one tax year (I-03-T04).

    **One live claim set per organisation and tax year** (``assets_ccaclaimset_one_per_year``):
    the claims themselves are the ``claim`` of the year's pools; the set carries the year's dates
    (``year_start`` later than the regular start for a short first year, I-03-T02), the status
    and the posting.

    - ``status`` — *Draft* → *Posted* (the tax-adjustment journal is in the ledger, I-03-T14) →
      *Reopened* (the journal reversed, editable again, I-03-T17) → *Posted* again. Any other move
      is refused (``tax.cca.status_transition``), and a new set starts as a draft; a posted set
      has its journal (database rule);
    - ``claim_max_even_if_loss`` — the accountant's "claim maximum even if it creates or increases
      a loss" choice;
    - ``journal`` (PROTECT: a claim's journal is never deleted under it), ``posted_at`` /
      ``posted_by``; with the posting (I-03-T14) ``claim_total``, ``amortization_reversed``,
      ``ni_before_cca`` and ``ni_after_cca`` as posted;
    - reopen (I-03-T17): ``reversal_journal``, ``reopened_at`` / ``reopened_by`` and the required
      ``reopen_reason`` (a reopened set has both — database rule);
    - ``feed_version`` / ``changed_at`` — the stale hook G-08 reads (``numo9.assets.cca_feed``);
    - ``version`` / ``changed_by`` — optimistic locking (I-03-T18, ``cca_posting.save_claims``).
    """

    audit_exclude: ClassVar[frozenset[str]] = frozenset(
        {"feed_version", "changed_at", "version", "changed_by"}
    )

    tax_year = models.PositiveSmallIntegerField(_("tax year"))
    year_start = models.DateField(_("first day of the tax year"))
    year_end = models.DateField(_("last day of the tax year"))
    status = models.CharField(
        _("status"), max_length=10, choices=ClaimStatus.choices, default=ClaimStatus.DRAFT
    )
    claim_max_even_if_loss = models.BooleanField(
        _("claim maximum even if it creates or increases a loss"), default=False
    )
    journal = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("journal"),
    )
    posted_at = models.DateTimeField(_("posted at"), null=True, blank=True)
    posted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("posted by"),
    )
    # What the posting booked (I-03-T14): the claim, the book amortization it took out of the tax
    # book and net income for tax before and after — the figures G-07 / G-08 read.
    claim_total = money_field(_("CCA claimed"))
    amortization_reversed = signed_money(_("book amortization reversed in the tax book"))
    ni_before_cca = signed_money(_("net income for tax before CCA"))
    ni_after_cca = signed_money(_("net income for tax after CCA"))
    # Reopen (I-03-T17): the reversal of the posted journal, who, when and why.
    reversal_journal = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reversal journal"),
    )
    reopened_at = models.DateTimeField(_("reopened at"), null=True, blank=True)
    reopened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reopened by"),
    )
    reopen_reason = models.CharField(_("reason for reopening"), max_length=500, blank=True)
    # The G-08 stale hook (I-03-T17): bumped whenever what the corporate tax computation reads
    # changes (claims saved, posted, reopened). G-08 keeps the version it computed with and is
    # out of date while it is lower (``numo9.assets.cca_feed``).
    feed_version = models.PositiveIntegerField(_("data version"), default=0, db_default=0)
    changed_at = models.DateTimeField(_("changed at"), null=True, blank=True)
    # Optimistic locking (I-03-T18): bumped by every saved change of the claims, posting and
    # reopening; a save names the version it was made from and is refused when it moved on.
    version = models.PositiveIntegerField(_("version"), default=1, db_default=1)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("last changed by"),
    )

    class Meta:
        ordering = ("-tax_year",)
        verbose_name = _("CCA claim set")
        verbose_name_plural = _("CCA claim sets")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "tax_year"),
                condition=models.Q(deleted_at__isnull=True),
                name="assets_ccaclaimset_one_per_year",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=ClaimStatus.values),
                name="assets_ccaclaimset_status_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(status=ClaimStatus.POSTED) | models.Q(journal__isnull=False),
                name="assets_ccaclaimset_posted_has_journal",
            ),
            models.CheckConstraint(
                condition=models.Q(year_start__lte=models.F("year_end")),
                name="assets_ccaclaimset_dates_ordered",
            ),
            models.CheckConstraint(
                condition=~models.Q(status=ClaimStatus.REOPENED)
                | (models.Q(reversal_journal__isnull=False) & ~models.Q(reopen_reason="")),
                name="assets_ccaclaimset_reopened_has_reversal_and_reason",
            ),
            models.CheckConstraint(
                condition=models.Q(tax_year__gte=1900, tax_year__lte=2999),
                name="assets_ccaclaimset_tax_year_range",
            ),
        ]

    def __str__(self) -> str:
        return self.audit_label()

    def audit_label(self) -> str:
        return str(_("CCA claim, tax year %(year)s") % {"year": self.tax_year})

    @staticmethod
    def may_move(current: str, new: str) -> bool:
        return current == new or new in TRANSITIONS.get(current, frozenset())

    def refuse_move(self, current: str, new: str) -> AssetsError:
        return AssetsError.on(
            "status",
            _("A %(current)s CCA claim can't become %(new)s.")
            % {
                "current": str(ClaimStatus(current).label).lower(),
                "new": str(ClaimStatus(new).label).lower(),
            },
            "tax.cca.status_transition",
        )

    def check_transition(self) -> None:
        """Refuse a status move the table doesn't allow; a new set starts as a draft."""
        if self._state.adding or self.pk is None:
            if self.status != ClaimStatus.DRAFT:
                raise self.refuse_move(ClaimStatus.DRAFT, self.status)
            return
        stored = (
            type(self)._base_manager.filter(pk=self.pk).values_list("status", flat=True).first()
        )
        if stored is not None and not self.may_move(stored, self.status):
            raise self.refuse_move(stored, self.status)

    def clean(self) -> None:
        super().clean()
        if self.year_end and self.year_end.year != self.tax_year:
            raise AssetsError.on(
                "year_end",
                _("The tax year %(year)s ends in %(year)s.") % {"year": self.tax_year},
                "tax.cca.year_end",
            )

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.check_transition()
        super().save(*args, **kwargs)

    @property
    def editable(self) -> bool:
        """Claims can change while the set is a draft or reopened (not while posted)."""
        return self.status != ClaimStatus.POSTED


class LossCarryForward(AuditedModel, OrgOwnedModel):
    """A non-capital loss carried forward from a tax year (I-03-T15).

    One live row per organisation and loss year (``assets_losscf_one_per_year``):
    ``amount_created`` — the year's non-capital loss (net income for tax after CCA below zero,
    the impact's ``carry_forward``); ``applied`` — what later years have used (G-08 applies losses
    oldest first, G-08-T06); ``remaining`` = created − applied (a database rule). ``claim_set`` is
    the posted CCA claim that recorded it: posting writes the row (``record_carry_forward``),
    reopening removes it (I-03-T17).
    """

    tax_year = models.PositiveSmallIntegerField(_("loss year"))
    claim_set = models.ForeignKey(
        CCAClaimSet,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="carry_forwards",
        verbose_name=_("CCA claim"),
    )
    amount_created = money_field(_("loss created"))
    applied = money_field(_("applied"))
    remaining = money_field(_("remaining"))

    class Meta:
        ordering = ("tax_year",)
        verbose_name = _("loss carry-forward")
        verbose_name_plural = _("loss carry-forwards")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "tax_year"),
                condition=models.Q(deleted_at__isnull=True),
                name="assets_losscf_one_per_year",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    amount_created__gte=0,
                    applied__gte=0,
                    applied__lte=models.F("amount_created"),
                    remaining=models.F("amount_created") - models.F("applied"),
                ),
                name="assets_losscf_amounts",
            ),
            models.CheckConstraint(
                condition=models.Q(tax_year__gte=1900, tax_year__lte=2999),
                name="assets_losscf_tax_year_range",
            ),
        ]

    def __str__(self) -> str:
        return self.audit_label()

    def audit_label(self) -> str:
        return str(_("Non-capital loss of the tax year %(year)s") % {"year": self.tax_year})

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.remaining = Decimal(self.amount_created) - Decimal(self.applied)
        super().save(*args, **kwargs)


__all__ = [
    "TRANSITIONS",
    "CCAClaimSet",
    "CCAPool",
    "ClaimStatus",
    "LossCarryForward",
    "OpeningSource",
]
