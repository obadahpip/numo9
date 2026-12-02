"""The CCA claim's feed to the corporate tax computation (G-08) and Schedule 8 (G-07), I-03.

**Stale hook** (I-03-T17) — G-08 (corporate tax) is built after I-03. What it reads from here
changes when claims are saved, posted or reopened; each such change calls ``mark_changed``, which
bumps the claim set's ``feed_version``, stamps ``changed_at`` and sends ``cca_claims_changed``
(``sender=CCAClaimSet``, ``organisation``, ``tax_year``, ``feed_version``, ``reason``). G-08 keeps
the version it computed with and asks ``is_stale(organisation, tax_year, computed_version)``: True
while the claim set has moved on, so its screen shows "out of date — recompute" and its result
can't be used until recomputed (the card's "G-08 marked stale"). Until G-08 exists nobody listens.

**Data feed** (I-03-T22) — ``schedule8_feed(organisation, tax_year)`` is what G-07 (Schedule 8 of
the T2) and G-08 (the tax computation) read, one call, no ORM in their code: the year's dates
and status, the claim set's ``feed_version`` (to store with their result and pass back to
``is_stale``), one ``Schedule8Line`` per class (the same pools as the screen and the export) and
the totals, the impact on net income for tax (CCA claimed, recapture as income, terminal loss as
a deduction, NI before / after) and the year's non-capital loss carry-forward. A posted year
reports what was posted; an open one what is on the screen now (``posted`` tells them apart).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.dispatch import Signal

from numo9.tenancy.context import org_context

from .cca_models import CCAClaimSet

#: Sent after every change G-08 depends on: kwargs organisation, tax_year, feed_version, reason.
cca_claims_changed = Signal()


def mark_changed(claims: CCAClaimSet, reason: str) -> int:
    """Bump the claim set's data version (inside the caller's transaction) and tell listeners."""
    from django.db.models import F
    from django.utils import timezone

    now = timezone.now()
    with org_context(claims.organisation):
        CCAClaimSet._base_manager.filter(pk=claims.pk).update(
            feed_version=F("feed_version") + 1, changed_at=now
        )
        version = int(
            CCAClaimSet._base_manager.filter(pk=claims.pk)
            .values_list("feed_version", flat=True)
            .get()
        )
    claims.feed_version, claims.changed_at = version, now
    cca_claims_changed.send(
        sender=CCAClaimSet,
        organisation=claims.organisation,
        tax_year=claims.tax_year,
        feed_version=version,
        reason=reason,
    )
    return version


def is_stale(organisation: Any, tax_year: int, computed_version: int | None) -> bool:
    """Whether a result computed with ``computed_version`` of the year's claims is out of date
    (no result yet → stale when the year has claims)."""
    with org_context(organisation):
        current = (
            CCAClaimSet.objects.filter(tax_year=tax_year)
            .values_list("feed_version", flat=True)
            .first()
        )
    if current is None:
        return False
    return computed_version is None or computed_version < current


@dataclass(frozen=True)
class Schedule8Line:
    """One class of Schedule 8."""

    class_no: str
    opening_ucc: Decimal
    additions: Decimal
    dispositions: Decimal
    adjustments: Decimal
    ucc_before_cca: Decimal
    max_cca: Decimal
    claim: Decimal
    closing_ucc: Decimal
    recapture: Decimal
    terminal_loss: Decimal


@dataclass(frozen=True)
class Schedule8Feed:
    """The CCA figures G-07 and G-08 read for a tax year (module docstring)."""

    tax_year: int
    year_start: dt.date
    year_end: dt.date
    status: str
    posted: bool
    feed_version: int
    lines: tuple[Schedule8Line, ...]
    claim_total: Decimal
    recapture_total: Decimal
    terminal_loss_total: Decimal
    closing_ucc_total: Decimal
    ni_before_cca: Decimal
    ni_after_cca: Decimal
    loss_carry_forward: Decimal


def schedule8_feed(organisation: Any, tax_year: int) -> Schedule8Feed:
    """The year's Schedule 8 lines, totals, impact and loss carry-forward (module docstring)."""
    from .cca_claims import ZERO, claim_set_of, impact, schedule_pools
    from .cca_models import ClaimStatus, LossCarryForward

    pools = schedule_pools(organisation, tax_year)
    claims = claim_set_of(organisation, tax_year)
    effect = impact(organisation, tax_year)
    posted = claims is not None and claims.status == ClaimStatus.POSTED
    with org_context(organisation):
        carried = LossCarryForward.objects.filter(tax_year=tax_year).first()
    lines = tuple(
        Schedule8Line(
            class_no=pool.class_no,
            opening_ucc=Decimal(pool.opening_ucc),
            additions=Decimal(pool.additions),
            dispositions=Decimal(pool.dispositions),
            adjustments=Decimal(pool.adjustments),
            ucc_before_cca=pool.ucc_before_cca,
            max_cca=Decimal(pool.max_cca),
            claim=Decimal(pool.claim),
            closing_ucc=Decimal(pool.closing_ucc),
            recapture=Decimal(pool.recapture),
            terminal_loss=Decimal(pool.terminal_loss),
        )
        for pool in pools
    )
    return Schedule8Feed(
        tax_year=tax_year,
        year_start=effect.year_start,
        year_end=effect.year_end,
        status=claims.status if claims is not None else ClaimStatus.DRAFT,
        posted=posted,
        feed_version=claims.feed_version if claims is not None else 0,
        lines=lines,
        claim_total=sum((line.claim for line in lines), ZERO),
        recapture_total=sum((line.recapture for line in lines), ZERO),
        terminal_loss_total=sum((line.terminal_loss for line in lines), ZERO),
        closing_ucc_total=sum((line.closing_ucc for line in lines), ZERO),
        ni_before_cca=claims.ni_before_cca if posted and claims else effect.ni_before_cca,
        ni_after_cca=claims.ni_after_cca if posted and claims else effect.ni_after_cca,
        loss_carry_forward=(
            Decimal(carried.remaining) if carried is not None else effect.carry_forward
        ),
    )


__all__ = [
    "Schedule8Feed",
    "Schedule8Line",
    "cca_claims_changed",
    "is_stale",
    "mark_changed",
    "schedule8_feed",
]
