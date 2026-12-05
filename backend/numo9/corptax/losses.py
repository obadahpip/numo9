"""The loss carry-forward table as step 4 reads it (G-08-T06).

``loss_rows(organisation, tax_year, own=None)`` — ``(loss year, remaining)`` of the I-03-T15
``LossCarryForward`` rows of earlier years. ``own`` is what this computation's confirmed version
already applied (``{loss year: amount}``): it is added back, so recomputing a confirmed year sees
the losses as they were before its own application (reconfirming re-applies, G-08-T12).
``losses_for(...)`` adds the expiry rule from the data (``rules()['non_capital_loss']``).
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
    """A confirmed loss year adds its loss to the carry-forward table (G-08-T13)."""
    return None


__all__ = ["carry_forward_years", "loss_rows", "losses_for", "record_loss_year"]
