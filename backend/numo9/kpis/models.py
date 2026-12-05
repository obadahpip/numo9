"""Management KPIs (H-13).

``KpiCostAccount`` (H-13-T03, edited through H-13-T07) — the organisation's **cost-account
mapping**: which general-ledger accounts are **fixed costs** and which are **variable costs**
besides cost of sales, for the ``fixed_costs`` and ``variable_costs`` data sources. A row names
either one account (a parent account includes its sub-accounts) or an account **group** — an
expense sub-type such as ``amortisation`` (every account of that sub-type). An account or a
sub-type is fixed or variable, never both (one live row per organisation and account / sub-type).
Removed rows are soft-deleted; every change is audited.
"""

from __future__ import annotations

from typing import ClassVar

from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

#: The expense sub-types an account group may name (``ledger.AccountSubtype``).
COST_SUBTYPES = ("cost_of_sales", "operating_expense", "amortisation", "other_expense")


class CostKind(models.TextChoices):
    FIXED = "fixed", _("Fixed cost")
    VARIABLE = "variable", _("Variable cost")


class KpiCostAccount(AuditedModel, OrgOwnedModel):
    """One account or account group mapped as a fixed or variable cost (module docstring)."""

    kind = models.CharField(_("cost kind"), max_length=8, choices=CostKind.choices)
    account = models.ForeignKey(
        "ledger.Account",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("account"),
    )
    subtype = models.CharField(
        _("account group (sub-type)"),
        max_length=32,
        blank=True,
        default="",
        choices=[(s, s) for s in COST_SUBTYPES],
    )

    class Meta:
        ordering = ("kind", "subtype", "account__code")
        verbose_name = _("KPI cost account")
        verbose_name_plural = _("KPI cost accounts")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(kind__in=CostKind.values), name="kpis_costaccount_kind_valid"
            ),
            # Exactly one of: an account, or an account group (sub-type).
            models.CheckConstraint(
                condition=(models.Q(account__isnull=False) & models.Q(subtype=""))
                | (models.Q(account__isnull=True) & models.Q(subtype__in=COST_SUBTYPES)),
                name="kpis_costaccount_account_or_group",
            ),
            models.UniqueConstraint(
                fields=("organisation", "account"),
                condition=models.Q(deleted_at__isnull=True, account__isnull=False),
                name="kpis_costaccount_one_per_account",
            ),
            models.UniqueConstraint(
                fields=("organisation", "subtype"),
                condition=models.Q(deleted_at__isnull=True) & ~models.Q(subtype=""),
                name="kpis_costaccount_one_per_group",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.kind}: {self.account_id or self.subtype}"

    def audit_label(self) -> str:
        return str(_("KPI cost account"))

