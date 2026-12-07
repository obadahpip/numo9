"""Year-to-date brought in from another payroll system (T-01-T43): ``YtdOpening``.

An organisation that starts its payroll in Numo9 part-way through a tax year has paid its
employees already that year — elsewhere. Their year-to-date amounts (gross, pensionable /
insurable earnings, CPP / CPP2 / QPP / QPP2 / EI / QPIP contributions, income tax, the employer's
share) are entered **once per worker per tax year**, ``as_at`` the last day paid by the other
system. The YTD accumulator (N-04-T03 ``statutory.ytd.ytd_for``) adds them to the pay-run lines
for every pay date after ``as_at`` in that tax year, so the **maxima** (CPP 4,230.45, EI
1,123.07 in 2026…) take what was already deducted into account in the next pay run.

``amounts`` holds the YTD fields by their accumulator names (``AMOUNT_FIELDS``) as strings;
``gross`` (T4 box 14) is kept too for the slips. Org-owned, audited.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any, ClassVar

from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

#: The YTD fields an opening may carry (the accumulator's names) plus gross pay (box 14).
AMOUNT_FIELDS: tuple[str, ...] = (
    "gross",
    "pensionable",
    "insurable",
    "qpip_insurable",
    "taxable_federal",
    "taxable_provincial",
    "cpp",
    "cpp2",
    "qpp",
    "qpp2",
    "ei",
    "qpip",
    "cpp_employer",
    "cpp2_employer",
    "qpp_employer",
    "qpp2_employer",
    "ei_employer",
    "qpip_employer",
    "federal_tax",
    "provincial_tax",
)


class YtdOpening(AuditedModel, OrgOwnedModel):
    """A worker's year-to-date payroll amounts for one tax year brought in from another payroll
    system (T-01-T43), as at the last day that system paid; added to the YTD accumulator for later
    pay dates of the year."""

    worker = models.ForeignKey(
        "people.Worker",
        on_delete=models.PROTECT,
        related_name="ytd_openings",
        verbose_name=_("worker"),
    )
    tax_year = models.PositiveIntegerField(_("tax year"))
    as_at = models.DateField(
        _("as at"), help_text=_("The last day paid by the other payroll system.")
    )
    amounts = models.JSONField(_("amounts"), default=dict, blank=True)
    source = models.CharField(_("source"), max_length=60, blank=True)

    class Meta:
        ordering = ("tax_year", "worker_id")
        verbose_name = _("year-to-date opening")
        verbose_name_plural = _("year-to-date openings")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "worker", "tax_year"),
                condition=models.Q(deleted_at__isnull=True),
                name="payroll_ytd_opening_unique",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.worker_id} · {self.tax_year}"

    def amount(self, field: str) -> Decimal:
        return Decimal(str((self.amounts or {}).get(field) or "0"))


def opening_amounts(worker: Any, organisation: Any, pay_date: dt.date) -> dict[str, Decimal]:
    """The worker's opening YTD that counts on ``pay_date`` (same tax year, after ``as_at``)."""
    org_id = getattr(organisation, "pk", organisation)
    found = YtdOpening._base_manager.filter(
        organisation_id=org_id,
        worker=worker,
        tax_year=pay_date.year,
        as_at__lt=pay_date,
        deleted_at__isnull=True,
    ).first()
    if found is None:
        return {}
    return {name: found.amount(name) for name in AMOUNT_FIELDS if name != "gross"}
