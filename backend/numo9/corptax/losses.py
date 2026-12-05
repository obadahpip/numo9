"""The loss carry-forward table as step 4 reads it (G-08-T06).

``loss_rows(organisation, tax_year, own=None)`` — ``(loss year, remaining)`` of the I-03-T15
``LossCarryForward`` rows of earlier years. ``own`` is what this computation's confirmed version
already applied (``{loss year: amount}``): it is added back, so recomputing a confirmed year sees
the losses as they were before its own application (reconfirming re-applies, G-08-T12).
``losses_for(...)`` adds the expiry rule from the data (``rules()['non_capital_loss']``).
``record_loss_year`` (G-08-T13) writes a confirmed loss year's loss to the table.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from numo9.tenancy.context import org_context

from .rates import rules
from .steps import AvailableLoss, available_losses


def loss_rows(
    organisation: Any, tax_year: int, own: dict[int, Decimal] | None = None
) -> list[tuple[int, Decimal]]:
    from numo9.assets.cca_models import LossCarryForward

    with org_context(organisation):
        rows = list(
            LossCarryForward.objects.filter(tax_year__lt=tax_year, deleted_at__isnull=True)
            .order_by("tax_year")
            .values_list("tax_year", "remaining")
        )
    back = own or {}
    return [
        (int(year), Decimal(remaining) + back.get(int(year), Decimal(0)))
        for year, remaining in rows
    ]


def carry_forward_years() -> int:
    return int(rules()["non_capital_loss"]["carry_forward_years"])


def losses_for(
    organisation: Any, tax_year: int, own: dict[int, Decimal] | None = None
) -> tuple[tuple[AvailableLoss, ...], tuple[AvailableLoss, ...]]:
    """(available, expired) losses for the year (module docstring)."""
    return available_losses(loss_rows(organisation, tax_year, own), tax_year, carry_forward_years())


def record_loss_year(computation: Any, version: Any) -> None:
    """A confirmed loss year adds its loss to the carry-forward table (G-08-T13), inside the
    confirmation's transaction.

    - a loss (net income for tax below 0, tax 0): the year's row holds it as created — a new row,
      or the row the CCA posting wrote (I-03-T15) updated to the computation's figure, which also
      counts the Schedule 1 adjustments; refused when later years already applied more than the
      new loss (``tax.corporate.loss_applied``);
    - no loss: a row of the year (from a CCA posting that saw a loss before the adjustments) is
      removed when nothing of it was applied, refused otherwise — as I-03's reopen does.
    """
    from django.utils.translation import gettext as _

    from numo9.assets.cca_models import LossCarryForward

    from .provision import ConfirmRefused

    loss = Decimal(version.loss_created)
    row = (
        LossCarryForward.objects.select_for_update()
        .filter(tax_year=computation.tax_year, deleted_at__isnull=True)
        .first()
    )
    if row is not None and Decimal(row.applied) > loss:
        raise ConfirmRefused(
            "tax.corporate.loss_applied",
            _(
                "%(applied)s of the tax year %(year)s's loss has been applied in a later year: "
                "reconfirm that year with less applied first."
            )
            % {"applied": f"{Decimal(row.applied):,.2f}", "year": computation.tax_year},
        )
    if loss <= 0:
        if row is not None:
            row.delete()
        return
    if row is None:
        row = LossCarryForward(organisation=computation.organisation, tax_year=computation.tax_year)
    row.amount_created = loss
    row.save()


__all__ = ["carry_forward_years", "loss_rows", "losses_for", "record_loss_year"]
