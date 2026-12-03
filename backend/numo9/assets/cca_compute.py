"""The CCA pool computation (I-03-T05 …): the Schedule 8 figures of a tax year's pools, worked out
from the asset register (I-01) and its disposals (I-05) instead of entered.

**Additions and dispositions** (I-03-T05) — ``aggregate(organisation, tax_year)`` groups, by CCA
class number, within the tax year (``cca_claims.year_dates``: the claim set's dates for a short
first year, else the organisation's year end):

- *additions* — the capital cost of every registered (or since disposed) asset that became
  available for use in the year (its in-service date in the year): its cost, up to the class's
  prescribed cost limit (Class 10.1 passenger vehicles, Class 54);
- *dispositions* — the disposition of every **posted** disposal of the year's class (I-05-T05:
  the lesser of the proceeds and the capital cost of the part disposed; a reversed disposal no
  longer counts).

Drafts and deleted assets never count; an asset without a CCA class has nothing to add.

``compute_pools(organisation, tax_year)`` writes the figures to the year's pools — a class with
flows and no pool gets one (its opening rolled from the previous year, I-03-T06) — and leaves
alone:

- a pool whose figures were **entered** (``CCAPool.entered``: a conversion's Schedule 8 brought
  in as it was filed, the earlier I-03 fixtures) — the register doesn't hold its history;
- a year whose CCA claim is **posted** (its pools are what was posted: reopen it first).

``schedule_pools`` (the screen, the Schedule 8 export and the G-07 / G-08 feed) computes before it
reads, and a disposal (I-05) recomputes its year when it is posted or reversed.

**Half-year rule** (I-03-T07, Income Tax Regulations s. 1100(2); Schedule 8 column "50 % rule") —
property acquired in the year gets only half a year's CCA: the base the rate applies to is reduced
by ``½ × net additions``, where the net additions are the additions **subject to the rule** less
the year's dispositions, when positive (``half_year_adjustment``). An addition is subject to the
rule when its class's flag is on (``CCAClass.half_year_rule``: off for the exempt classes, e.g.
Class 12) and the asset's own flag (``FixedAsset.half_year_rule``, starting from the class's) is
on. The reduction is the pool's ``adjustments`` (negative); the UCC itself is not reduced (the
closing UCC is UCC before CCA − claim).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import Q, Sum

from numo9.tenancy.context import org_context

from .book import cents
from .cca_models import CCAPool, ClaimStatus, OpeningSource
from .models import AssetStatus, FixedAsset, cca_sort_key

ZERO = Decimal("0.00")


@dataclass
class ClassFlows:
    """One class's flows in the tax year (module docstring)."""

    class_no: str
    additions: Decimal = ZERO
    dispositions: Decimal = ZERO
    #: Additions subject to the half-year rule (I-03-T07).
    half_year_additions: Decimal = ZERO

    @property
    def adjustment(self) -> Decimal:
        """The pool's half-year / AII adjustment (I-03-T07 …)."""
        return half_year_adjustment(self.half_year_additions, self.dispositions)


def half_year_adjustment(subject_additions: Decimal, dispositions: Decimal) -> Decimal:
    """``−½ × max(0, additions subject to the rule − dispositions)``, half-up to the cent."""
    net = Decimal(subject_additions) - Decimal(dispositions)
    if net <= 0:
        return ZERO
    return -cents(net / 2)


def subject_to_half_year(asset: FixedAsset) -> bool:
    """Whether the asset's addition is subject to the half-year rule (module docstring)."""
    return bool(asset.half_year_rule and asset.cca_class and asset.cca_class.half_year_rule)


def capital_cost(asset: FixedAsset) -> Decimal:
    """The asset's capital cost for CCA: its cost, up to its class's prescribed limit."""
    cost = Decimal(asset.cost)
    cap = getattr(asset.cca_class, "cost_cap", None)
    return cents(min(cost, Decimal(cap)) if cap is not None else cost)


def added_assets(organisation: Any, start: dt.date, end: dt.date) -> list[FixedAsset]:
    """Registered (or since disposed) assets with a CCA class available for use from ``start`` to
    ``end``."""
    with org_context(organisation):
        return list(
            FixedAsset.objects.filter(
                deleted_at__isnull=True,
                status__in=(AssetStatus.REGISTERED, AssetStatus.DISPOSED),
                cca_class__isnull=False,
                in_service_date__gte=start,
                in_service_date__lte=end,
            )
            .select_related("cca_class")
            .order_by("in_service_date", "pk")
        )


def aggregate(organisation: Any, tax_year: int) -> dict[str, ClassFlows]:
    """Additions and dispositions by class within the tax year (module docstring)."""
    from .cca_claims import year_dates
    from .disposal_models import AssetDisposal, DisposalStatus

    start, end = year_dates(organisation, tax_year)
    flows: dict[str, ClassFlows] = {}

    def of(class_no: str) -> ClassFlows:
        return flows.setdefault(class_no, ClassFlows(class_no))

    for asset in added_assets(organisation, start, end):
        assert asset.cca_class is not None  # noqa: S101 — filtered
        cost = capital_cost(asset)
        found = of(asset.cca_class.class_no)
        found.additions += cost
        if subject_to_half_year(asset):
            found.half_year_additions += cost
    with org_context(organisation):
        rows = (
            AssetDisposal.objects.filter(status=DisposalStatus.POSTED, tax_year=tax_year)
            .values("cca_class_no")
            .annotate(total=Sum("tax_disposition"))
            .order_by("cca_class_no")
        )
        for row in rows:
            of(row["cca_class_no"]).dispositions += Decimal(row["total"] or ZERO)
    return dict(sorted(flows.items(), key=lambda item: cca_sort_key(item[0])))


def year_is_posted(organisation: Any, tax_year: int) -> bool:
    from .cca_claims import claim_set_of

    claims = claim_set_of(organisation, tax_year)
    return claims is not None and claims.status == ClaimStatus.POSTED


def apply_flows(pool: CCAPool, flows: ClassFlows) -> None:
    """Write the class's flows to the pool, keeping the stored closing UCC in step."""
    before = Decimal(pool.additions) - Decimal(pool.dispositions)
    pool.additions = cents(flows.additions)
    pool.dispositions = cents(flows.dispositions)
    pool.adjustments = flows.adjustment
    pool.closing_ucc = Decimal(pool.closing_ucc) + (pool.additions - pool.dispositions - before)


def compute_pools(organisation: Any, tax_year: int) -> list[CCAPool]:
    """Compute the year's pools from the register (module docstring); returns them in class
    order. Nothing changes in a posted year or on an entered pool."""
    from .cca_claims import roll_forward, year_pools

    if year_is_posted(organisation, tax_year):
        return year_pools(organisation, tax_year)
    roll_forward(organisation, tax_year)
    flows = aggregate(organisation, tax_year)
    with org_context(organisation), transaction.atomic():
        pools = {
            pool.class_no: pool
            for pool in CCAPool.objects.select_for_update().filter(tax_year=tax_year)
        }
        for class_no in sorted(set(pools) | set(flows), key=cca_sort_key):
            pool = pools.get(class_no)
            found = flows.get(class_no, ClassFlows(class_no))
            if pool is None:
                if not (found.additions or found.dispositions):
                    continue
                pool = CCAPool(
                    organisation=organisation,
                    tax_year=tax_year,
                    class_no=class_no,
                    opening_source=OpeningSource.ROLLED,
                )
            if pool.entered:
                continue
            apply_flows(pool, found)
            pool.save()
    return year_pools(organisation, tax_year)


def has_register_flows(organisation: Any, tax_year: int) -> bool:
    """Whether the register adds to or disposes of a class in the tax year (the schedule of such
    a year exists even before any pool)."""
    from .cca_claims import year_dates
    from .disposal_models import AssetDisposal, DisposalStatus

    start, end = year_dates(organisation, tax_year)
    with org_context(organisation):
        added = (
            FixedAsset.objects.filter(
                deleted_at__isnull=True,
                status__in=(AssetStatus.REGISTERED, AssetStatus.DISPOSED),
                cca_class__isnull=False,
            )
            .filter(Q(in_service_date__gte=start) & Q(in_service_date__lte=end))
            .exists()
        )
        return (
            added
            or AssetDisposal.objects.filter(
                status=DisposalStatus.POSTED, tax_year=tax_year
            ).exists()
        )


__all__ = [
    "ClassFlows",
    "aggregate",
    "capital_cost",
    "compute_pools",
    "half_year_adjustment",
    "has_register_flows",
]
