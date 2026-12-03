"""Disposals (I-05-T02): ``AssetDisposal`` — the sale, scrap, trade-in or loss of a fixed asset.

Imported by ``numo9.assets.models`` (Django finds the model there); kept in its own module like the
depreciation runs and the CCA pools. One row per **posted** disposal (the preview writes nothing):
org-owned, audited, row-level security.

What happened:

- ``asset`` (PROTECT) and ``asset_type`` — the type at the disposal (its accounts are the journal's;
  the register ↔ GL reconciliation groups by it);
- ``disposal_date``; ``kind`` — sale / scrap / trade-in / lost (``DisposalKind``);
- ``proceeds`` — in CAD (0.00 for a scrap or a loss); ``currency`` + ``foreign_proceeds`` +
  ``exchange_rate`` when the proceeds were in another currency, translated at the rate of the
  disposal date (R-01) — all three or none;
- ``cost_pct`` — the share of the asset's **remaining** cost disposed (100 for the whole asset;
  0 < pct ≤ 100): a partial disposal leaves the rest registered and amortizing;
- ``invoice`` (D-03a) or ``bank_transaction`` (F-01 receive money) — the document the proceeds came
  in by, at most one (I-05-T08); ``trade_in_for`` — the new asset a trade-in went towards.

The accounting book (I-05-T03 / T04), as posted:

- ``cost_before`` — the asset's cost still carried before this disposal; ``cost_disposed`` — the
  share removed;
- ``catch_up`` — the amortization charged to the disposal date first (from ``catch_up_from``,
  ``catch_up_months`` months); ``accum_before`` — the accumulated amortization at the disposal
  date, catch-up included; ``accum_disposed`` — the share removed;
- ``nbv_disposed`` = cost − accumulated removed (database rule) and ``gain_loss`` = proceeds −
  NBV (database rule; negative = loss);
- ``resume_from`` / ``year_opening_after`` — after a **partial** disposal, the first month the rest
  is amortized from and (declining balance) the accumulated amortization at the start of that
  fiscal year for the rest, so the next depreciation run continues where the disposal left it.

The tax book (I-05-T05): ``tax_year`` and ``cca_class_no`` — the pool the disposition went to;
``capital_cost`` — the capital cost of the part disposed; ``tax_disposition`` — the lesser of the
proceeds and the capital cost (database rule: never above either); ``capital_gain`` — proceeds above
the capital cost (0.00 when none; ``has_capital_gain`` is the flag).

The posting: ``journal`` (PROTECT; required once posted), ``posted_at`` / ``posted_by``;
``status`` posted → reversed (I-05-T07) with ``reversal_journal``, ``reversed_at`` / ``reversed_by``
and ``reversal_reason`` (both required once reversed). **One live posted disposal of the whole
asset** (``assets_disposal_one_full_per_asset``): a second full disposal is refused by the database
even past every check.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

from .models import CCA_CLASS_NO_PATTERN
from .run_models import MONEY_DIGITS, MONEY_PLACES, money_field

HUNDRED = Decimal("100.00")


class DisposalKind(models.TextChoices):
    SALE = "sale", _("Sale")
    SCRAP = "scrap", _("Scrap")
    TRADE_IN = "trade_in", _("Trade-in")
    LOST = "lost", _("Lost or stolen")


class DisposalStatus(models.TextChoices):
    POSTED = "posted", _("Posted")
    REVERSED = "reversed", _("Reversed")


def signed_money(label: Any) -> Any:
    return models.DecimalField(
        label, max_digits=MONEY_DIGITS, decimal_places=MONEY_PLACES, default=Decimal("0.00")
    )


class AssetDisposal(AuditedModel, OrgOwnedModel):
    """A posted disposal of (part of) a fixed asset (module docstring)."""

    asset = models.ForeignKey(
        "assets.FixedAsset",
        on_delete=models.PROTECT,
        related_name="disposals",
        verbose_name=_("asset"),
    )
    asset_type = models.ForeignKey(
        "assets.AssetType", on_delete=models.PROTECT, related_name="+", verbose_name=_("asset type")
    )
    disposal_date = models.DateField(_("disposal date"))
    kind = models.CharField(_("type"), max_length=10, choices=DisposalKind.choices)
    status = models.CharField(
        _("status"), max_length=10, choices=DisposalStatus.choices, default=DisposalStatus.POSTED
    )
    proceeds = money_field(_("proceeds"))
    currency = models.CharField(_("proceeds currency"), max_length=3, blank=True)
    foreign_proceeds = models.DecimalField(
        _("proceeds in their currency"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        null=True,
        blank=True,
    )
    exchange_rate = models.DecimalField(
        _("exchange rate"), max_digits=20, decimal_places=10, null=True, blank=True
    )
    cost_pct = models.DecimalField(
        _("part disposed (%)"), max_digits=5, decimal_places=2, default=HUNDRED
    )
    invoice = models.ForeignKey(
        "sales.Invoice",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="asset_disposals",
        verbose_name=_("invoice"),
    )
    bank_transaction = models.ForeignKey(
        "banking.BankTransaction",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="asset_disposals",
        verbose_name=_("receive money"),
    )
    trade_in_for = models.ForeignKey(
        "assets.FixedAsset",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="trade_ins",
        verbose_name=_("traded in for"),
    )
    notes = models.CharField(_("notes"), max_length=500, blank=True)
    # accounting book
    cost_before = money_field(_("cost before"))
    cost_disposed = money_field(_("cost removed"))
    catch_up = money_field(_("amortization to the disposal date"))
    catch_up_from = models.DateField(_("catch-up from"), null=True, blank=True)
    catch_up_months = models.PositiveIntegerField(_("catch-up months"), default=0)
    accum_before = money_field(_("accumulated amortization at the disposal date"))
    accum_disposed = money_field(_("accumulated amortization removed"))
    nbv_disposed = signed_money(_("net book value removed"))
    gain_loss = signed_money(_("gain or (loss)"))
    resume_from = models.DateField(_("amortization resumes from"), null=True, blank=True)
    year_opening_after = models.DecimalField(
        _("fiscal-year opening accumulated amortization of the rest"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        null=True,
        blank=True,
    )
    # tax book
    tax_year = models.PositiveSmallIntegerField(_("tax year"))
    cca_class_no = models.CharField(_("CCA class"), max_length=5)
    capital_cost = money_field(_("capital cost disposed"))
    tax_disposition = money_field(_("disposition (lesser of proceeds and capital cost)"))
    capital_gain = money_field(_("capital gain"))
    # posting
    journal = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("journal"),
    )
    reversal_journal = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reversal journal"),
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
    reversed_at = models.DateTimeField(_("reversed at"), null=True, blank=True)
    reversed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("reversed by"),
    )
    reversal_reason = models.CharField(_("reversal reason"), max_length=500, blank=True)

    class Meta:
        ordering = ("-disposal_date", "-created_at")
        verbose_name = _("asset disposal")
        verbose_name_plural = _("asset disposals")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("asset",),
                condition=models.Q(
                    status=DisposalStatus.POSTED, cost_pct=HUNDRED, deleted_at__isnull=True
                ),
                name="assets_disposal_one_full_per_asset",
            ),
            models.CheckConstraint(
                condition=models.Q(kind__in=DisposalKind.values), name="assets_disposal_kind_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=DisposalStatus.values),
                name="assets_disposal_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(cost_pct__gt=0, cost_pct__lte=HUNDRED),
                name="assets_disposal_cost_pct_range",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    proceeds__gte=0,
                    cost_before__gte=0,
                    cost_disposed__gte=0,
                    cost_disposed__lte=models.F("cost_before"),
                    catch_up__gte=0,
                    accum_before__gte=0,
                    accum_disposed__gte=0,
                    accum_disposed__lte=models.F("accum_before"),
                    capital_cost__gte=0,
                    tax_disposition__gte=0,
                    capital_gain__gte=0,
                ),
                name="assets_disposal_amounts_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    nbv_disposed=models.F("cost_disposed") - models.F("accum_disposed")
                ),
                name="assets_disposal_nbv_adds_up",
            ),
            models.CheckConstraint(
                condition=models.Q(gain_loss=models.F("proceeds") - models.F("nbv_disposed")),
                name="assets_disposal_gain_adds_up",
            ),
            models.CheckConstraint(
                condition=models.Q(tax_disposition__lte=models.F("proceeds"))
                & models.Q(tax_disposition__lte=models.F("capital_cost")),
                name="assets_disposal_disposition_lesser",
            ),
            models.CheckConstraint(
                condition=models.Q(currency="", foreign_proceeds__isnull=True)
                | (~models.Q(currency="") & models.Q(foreign_proceeds__isnull=False))
                & models.Q(exchange_rate__isnull=False),
                name="assets_disposal_foreign_complete",
            ),
            models.CheckConstraint(
                condition=models.Q(invoice__isnull=True) | models.Q(bank_transaction__isnull=True),
                name="assets_disposal_one_link",
            ),
            models.CheckConstraint(
                condition=models.Q(cca_class_no__regex=CCA_CLASS_NO_PATTERN),
                name="assets_disposal_class_no_format",
            ),
            models.CheckConstraint(
                condition=models.Q(journal__isnull=False), name="assets_disposal_posted_has_journal"
            ),
            models.CheckConstraint(
                condition=~models.Q(status=DisposalStatus.REVERSED)
                | (models.Q(reversal_journal__isnull=False) & ~models.Q(reversal_reason="")),
                name="assets_disposal_reversed_has_reversal_and_reason",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "disposal_date"), name="assets_disposal_date_idx"),
            models.Index(fields=("organisation", "asset"), name="assets_disposal_asset_idx"),
        ]

    def __str__(self) -> str:
        return self.audit_label()

    def audit_label(self) -> str:
        return str(
            _("Disposal of %(asset)s on %(date)s")
            % {"asset": self.asset, "date": self.disposal_date.isoformat()}
        )

    @property
    def is_full(self) -> bool:
        return Decimal(self.cost_pct) == HUNDRED

    @property
    def has_capital_gain(self) -> bool:
        """The capital-gain flag: proceeds above the capital cost (I-05-T05)."""
        return Decimal(self.capital_gain) > 0

    @property
    def is_gain(self) -> bool:
        return Decimal(self.gain_loss) > 0
