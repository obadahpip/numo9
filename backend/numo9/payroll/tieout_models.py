"""Register ↔ payroll journal tie-out results (N-05-T07).

Imported by ``numo9.payroll.models``. ``PayrollTieOut`` — the latest check of one posted run
(one row per run, replaced by every check): ``status`` ok / failed, ``rows`` — per GL account the
register's amount, the journal's and the difference (``[{"account", "code", "name", "register",
"journal", "difference"}]``, signed debit − credit), the journal checked, when and by whom (empty
= the check after posting). Organisation data (RLS); the checks that fail are audited
(``payroll.payrun.tieout_failed``).
"""

from __future__ import annotations

from typing import ClassVar

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.tenancy.models import OrgOwnedModel

from .run_models import PayRun, money_field


class TieOutStatus(models.TextChoices):
    OK = "ok", _("Ties to the journal")
    FAILED = "failed", _("Doesn't tie to the journal")


class PayrollTieOut(OrgOwnedModel):
    """The latest register ↔ journal check of a run (module docstring)."""

    run = models.OneToOneField(
        PayRun, on_delete=models.CASCADE, related_name="tieout", verbose_name=_("pay run")
    )
    journal = models.ForeignKey(
        "ledger.JournalEntry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("payroll journal"),
    )
    status = models.CharField(_("status"), max_length=8, choices=TieOutStatus.choices)
    rows = models.JSONField(_("accounts"), default=list, blank=True)
    difference = money_field(_("largest difference"))
    checked_at = models.DateTimeField(_("checked at"))
    checked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("checked by"),
    )

    class Meta:
        ordering = ("-checked_at", "-id")
        verbose_name = _("payroll register tie-out")
        verbose_name_plural = _("payroll register tie-outs")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(status__in=TieOutStatus.values),
                name="payroll_tieout_status_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.run} · {self.get_status_display()}"
