"""The CCA claim services (I-03): roll-forward, impact, optimal claim, posting, reopen.

**Opening UCC roll-forward** (I-03-T06) — ``roll_forward(organisation, tax_year)`` makes the
year's pools start where the previous year's ended: every pool of ``tax_year − 1`` gives the year
a pool of the same class whose ``opening_ucc`` is the previous ``closing_ucc`` (``opening_source``
*rolled*). A pool already there with a *rolled* opening is brought up to date (the previous year
was reopened and its claim changed); a pool whose opening was **entered at conversion**
(``enter_opening``, *entered*) is the first year Numo9 keeps and is never overwritten. A class
whose previous closing UCC is 0.00 gets no new pool (nothing to carry), but an existing one is
updated. A posted claim set's year is not changed (reopen it first): its pools are what was
posted. Returns the year's pools in class order.

The pools' other figures are **stored** (``numo9.assets.cca_models``): this module reads them; the
additions / dispositions aggregation (I-03-T05) and the half-year, AII, max CCA, recapture /
terminal loss and UCC carry-forward calculations (I-03-T07 … T10, T16) write them later.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .cca_models import CCAClaimSet, CCAPool, ClaimStatus, OpeningSource
from .models import AssetsError

ZERO = Decimal("0.00")


def year_pools(organisation: Any, tax_year: int) -> list[CCAPool]:
    """The live pools of the tax year, in class order."""
    with org_context(organisation):
        return list(CCAPool.objects.filter(tax_year=tax_year).order_by("sort_key", "class_no"))


def claim_set_of(organisation: Any, tax_year: int) -> CCAClaimSet | None:
    with org_context(organisation):
        found: CCAClaimSet | None = CCAClaimSet.objects.filter(tax_year=tax_year).first()
        return found


def refuse_posted(organisation: Any, tax_year: int) -> None:
    claims = claim_set_of(organisation, tax_year)
    if claims is not None and claims.status == ClaimStatus.POSTED:
        raise AssetsError.on(
            "status",
            _(
                "The CCA claim for the tax year %(year)s is posted: reopen it before changing its "
                "pools."
            )
            % {"year": tax_year},
            "tax.cca.posted",
        )


def roll_forward(organisation: Any, tax_year: int) -> list[CCAPool]:
    """Open the year's pools from the previous year's closing UCC (module docstring)."""
    claims = claim_set_of(organisation, tax_year)
    if claims is not None and claims.status == ClaimStatus.POSTED:
        return year_pools(organisation, tax_year)
    previous = {pool.class_no: pool for pool in year_pools(organisation, tax_year - 1)}
    with org_context(organisation), transaction.atomic():
        current = {pool.class_no: pool for pool in year_pools(organisation, tax_year)}
        for class_no, before in previous.items():
            closing = Decimal(before.closing_ucc)
            pool = current.get(class_no)
            if pool is None:
                if closing == ZERO:
                    continue
                pool = CCAPool(
                    organisation=organisation,
                    tax_year=tax_year,
                    class_no=class_no,
                    opening_ucc=closing,
                    opening_source=OpeningSource.ROLLED,
                )
                pool.save()
                current[class_no] = pool
            elif pool.opening_source == OpeningSource.ROLLED and pool.opening_ucc != closing:
                pool.opening_ucc = closing
                pool.save()
    return year_pools(organisation, tax_year)


def enter_opening(organisation: Any, tax_year: int, class_no: str, amount: Decimal) -> CCAPool:
    """The opening UCC of a class entered at conversion (the first year Numo9 keeps): never
    replaced by a roll-forward."""
    refuse_posted(organisation, tax_year)
    with org_context(organisation), transaction.atomic():
        pool: CCAPool | None = CCAPool.objects.filter(tax_year=tax_year, class_no=class_no).first()
        if pool is None:
            pool = CCAPool(organisation=organisation, tax_year=tax_year, class_no=class_no)
        pool.opening_ucc = Decimal(amount).quantize(Decimal("0.01"))
        pool.opening_source = OpeningSource.ENTERED
        pool.clean()
        pool.save()
        return pool


__all__ = ["claim_set_of", "enter_opening", "roll_forward", "year_pools"]
