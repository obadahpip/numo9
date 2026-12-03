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

**Accelerated Investment Incentive and immediate expensing** (I-03-T08) — both are **data**,
effective-dated by the day the property became available for use (``data/cca_incentives_ca.json``,
``aii_factor`` / ``immediate_expensing_limit``; a rule change is a new row):

- *AII* (s. 1100(2) as amended, 2018): an asset flagged ``aii_flag`` of a class that allows it
  (``CCAClass.aii_eligible``) and available for use inside a window takes that window's
  **factor** instead of the half-year rule: 1.5 from 21 Nov 2018 to 2023 (the adjustment adds
  ``½ × the net AII additions``), 1.0 from 2024 to 2027 (no half-year reduction); after 2027 —
  no row — the half-year rule again. The year's dispositions net the additions subject to the
  half-year rule first, then the AII additions (highest factor last).
- *Immediate expensing* (s. 1100(0.1), 2021–2023): an asset flagged ``immediate_expensing`` of a
  class that allows it, available for use inside the window, is deducted in full up to the
  year's **limit** (1,500,000.00, shared by every class in class order, pro-rated for a short
  tax year); the part above the limit joins the half-year additions. ``ClassFlows.
  immediate_expensing`` is the amount the class deducts in full (the maximum CCA adds it,
  I-03-T09).

**Maximum CCA** (I-03-T09, s. 1100(1)–(3)) — ``max_cca(…)`` with the class version in force at
the tax year end (``class_for_year``):

- *declining balance* — ``rate × (UCC before CCA + adjustment − immediate expensing)`` (never
  below 0), **pro-rated by days / 365 for a short tax year** (``TaxYear.prorate``: 1,000.00 over
  1 Jul – 31 Dec → 504.11), plus the immediate expensing deducted in full;
- *straight-line* (Class 13, leasehold improvements; no rate) — each improvement still held at
  the year end gives ``capital cost / years``, the years being its term (the asset's useful life,
  rounded up to whole years) kept between 5 and 40 (Schedule III), half of it in the year it is
  added when subject to the half-year rule; the sum is pro-rated for a short year the same way;
- never more than the UCC before CCA, and 0 when that is 0 or negative (recapture, I-03-T10).

``compute_pools`` writes it to ``max_cca``; a claim above a lower new maximum comes down to it.

**Recapture and terminal loss** (I-03-T10, ITA s. 13(1) and 20(16)) — at the year end:

- a class whose UCC before CCA is **negative** has a *recapture* of that amount (income, added by
  G-08 on Schedule 1): no CCA (maximum and claim 0.00), closing UCC 0.00;
- a class with UCC left and **no property** at the year end — the register held property of the
  class and every one of them was disposed of by then (``class_emptied``) — has a *terminal
  loss* of the UCC (a deduction): no CCA, closing UCC 0.00. A class known only from an entered
  opening (no asset of it in the register) is never taken as empty.

**UCC carry-forward** (I-03-T16) — a pool closes at UCC before CCA − claim
(``cca_posting.closing_ucc``): a claim below the maximum leaves the unclaimed CCA in the UCC, so
the next year opens that much higher (the roll-forward, I-03-T06, carries it). Saving claims
(``save_claims``) moves the closing UCC with them, on computed and entered pools alike.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

from django.db import transaction
from django.db.models import Q, Sum

from numo9.tenancy.context import org_context

from .book import cents
from .cca_models import CCAPool, ClaimStatus, OpeningSource
from .models import AssetStatus, FixedAsset, cca_sort_key

ZERO = Decimal("0.00")
ONE = Decimal("1")
INCENTIVES_PATH = Path(__file__).parent / "data" / "cca_incentives_ca.json"


@cache
def load_incentives() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(INCENTIVES_PATH.read_text(encoding="utf-8"))
    return data


def _in_force(rows: list[dict[str, Any]], day: dt.date) -> dict[str, Any] | None:
    for row in rows:
        start = dt.date.fromisoformat(row["from"])
        end = dt.date.fromisoformat(row["to"]) if row.get("to") else None
        if start <= day and (end is None or day <= end):
            return row
    return None


def aii_factor(day: dt.date) -> Decimal | None:
    """The AII factor for property available for use on ``day`` (None: the half-year rule)."""
    row = _in_force(load_incentives()["aii"], day)
    return Decimal(row["factor"]) if row else None


def immediate_expensing_limit(day: dt.date) -> Decimal | None:
    """The annual immediate-expensing limit for property available for use on ``day`` (None:
    no immediate expensing then)."""
    row = _in_force(load_incentives()["immediate_expensing"], day)
    return Decimal(row["annual_limit"]) if row else None


@dataclass
class ClassFlows:
    """One class's flows in the tax year (module docstring)."""

    class_no: str
    additions: Decimal = ZERO
    dispositions: Decimal = ZERO
    #: Additions subject to the half-year rule (I-03-T07).
    half_year_additions: Decimal = ZERO
    #: AII additions by factor (I-03-T08).
    aii_additions: dict[Decimal, Decimal] = field(default_factory=dict)
    #: Designated immediate expensing property and the part of it deducted in full (I-03-T08).
    immediate_expensing_additions: Decimal = ZERO
    immediate_expensing: Decimal = ZERO

    @property
    def adjustment(self) -> Decimal:
        """The pool's half-year / AII adjustment (I-03-T07, T08): the dispositions net the
        half-year additions first, then the AII additions (lowest factor first)."""
        left = Decimal(self.dispositions)
        total = half_year_adjustment(self.half_year_additions, left)
        left = max(ZERO, left - Decimal(self.half_year_additions))
        for factor in sorted(self.aii_additions):
            amount = self.aii_additions[factor]
            net = max(ZERO, amount - left)
            left = max(ZERO, left - amount)
            total += cents(net * (factor - ONE))
        return total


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

    expensing: list[tuple[FixedAsset, Decimal]] = []
    for asset in added_assets(organisation, start, end):
        assert asset.cca_class is not None  # noqa: S101 — filtered
        assert asset.in_service_date is not None  # noqa: S101 — filtered
        cost = capital_cost(asset)
        found = of(asset.cca_class.class_no)
        found.additions += cost
        factor = aii_factor(asset.in_service_date)
        if (
            asset.immediate_expensing
            and asset.cca_class.immediate_expensing_eligible
            and immediate_expensing_limit(asset.in_service_date) is not None
        ):
            found.immediate_expensing_additions += cost
            expensing.append((asset, cost))
        elif asset.aii_flag and asset.cca_class.aii_eligible and factor is not None:
            found.aii_additions[factor] = found.aii_additions.get(factor, ZERO) + cost
        elif subject_to_half_year(asset):
            found.half_year_additions += cost
    if expensing:
        expense_within_limit(organisation, tax_year, expensing, flows)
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


def expense_within_limit(
    organisation: Any,
    tax_year: int,
    expensing: list[tuple[FixedAsset, Decimal]],
    flows: dict[str, ClassFlows],
) -> None:
    """Deduct the designated immediate expensing property in full up to the year's limit (shared
    by the classes in class order, pro-rated for a short year); the rest joins the half-year
    additions (module docstring)."""
    from .cca_claims import year_dates
    from .tax_year import TaxYear

    start, end = year_dates(organisation, tax_year)
    year = TaxYear.of(organisation, tax_year, start)
    limits = [
        immediate_expensing_limit(asset.in_service_date)
        for asset, _cost in expensing
        if asset.in_service_date is not None
    ]
    left = year.prorate(max((limit for limit in limits if limit is not None), default=ZERO))

    def order(item: tuple[FixedAsset, Decimal]) -> tuple[int, dt.date]:
        asset = item[0]
        number = asset.cca_class.class_no if asset.cca_class is not None else ""
        return cca_sort_key(number), asset.in_service_date or end

    ordered = sorted(expensing, key=order)
    for asset, cost in ordered:
        assert asset.cca_class is not None  # noqa: S101 — filtered
        found = flows[asset.cca_class.class_no]
        deducted = min(cost, left)
        found.immediate_expensing += deducted
        left -= deducted
        if cost > deducted and subject_to_half_year(asset):
            found.half_year_additions += cost - deducted


# ---- maximum CCA (I-03-T09) ----------------------------------------------------------------------

#: The term of a straight-line (Class 13) improvement, in years: at least 5, at most 40.
SL_MIN_YEARS, SL_MAX_YEARS = 5, 40
HUNDRED = Decimal("100")


def class_for_year(class_no: str, year_end: dt.date) -> Any:
    """The version of the class in force at the tax year end, else its latest earlier version (a
    class closed to new property — Class 53 after 2025 — keeps its rate for the pool)."""
    from .models import CCAClass, class_on

    found = class_on(class_no, year_end)
    if found is not None:
        return found
    return (
        CCAClass.objects.filter(class_no=class_no, effective_from__lte=year_end)
        .order_by("-effective_from")
        .first()
    )


def held_assets(organisation: Any, class_no: str, start: dt.date, end: dt.date) -> list[Any]:
    """Assets of the class in service by ``end`` and not entirely disposed of by then."""
    from .disposal_models import AssetDisposal, DisposalStatus

    with org_context(organisation):
        assets = list(
            FixedAsset.objects.filter(
                deleted_at__isnull=True,
                status__in=(AssetStatus.REGISTERED, AssetStatus.DISPOSED),
                cca_class__class_no=class_no,
                in_service_date__lte=end,
            ).select_related("cca_class")
        )
        gone = set(
            AssetDisposal.objects.filter(
                status=DisposalStatus.POSTED,
                cost_pct=Decimal("100.00"),
                disposal_date__lte=end,
                asset_id__in=[asset.pk for asset in assets],
            ).values_list("asset_id", flat=True)
        )
    return [asset for asset in assets if asset.pk not in gone]


def straight_line_annual(asset: FixedAsset, start: dt.date) -> Decimal:
    """One Class 13 improvement's CCA for the year (module docstring)."""
    months = int(asset.useful_life_months or SL_MIN_YEARS * 12)
    years = min(max(-(-months // 12), SL_MIN_YEARS), SL_MAX_YEARS)
    annual = capital_cost(asset) / years
    added = asset.in_service_date is not None and asset.in_service_date >= start
    if added and subject_to_half_year(asset):
        annual /= 2
    return annual


def max_cca(
    organisation: Any,
    tax_year: int,
    pool: CCAPool,
    flows: ClassFlows,
) -> Decimal:
    """The class's maximum CCA for the year (module docstring)."""
    from .cca_claims import year_dates
    from .tax_year import TaxYear

    start, end = year_dates(organisation, tax_year)
    year = TaxYear.of(organisation, tax_year, start)
    ucc = pool.ucc_before_cca
    if ucc <= 0:
        return ZERO
    found = class_for_year(pool.class_no, end)
    if found is None:
        return ZERO
    if found.rate is None:  # straight-line over the term (Class 13)
        annual = sum(
            (
                straight_line_annual(asset, start)
                for asset in held_assets(organisation, pool.class_no, start, end)
            ),
            ZERO,
        )
        return min(year.prorate(annual), ucc)
    expensed = min(flows.immediate_expensing, ucc)
    base = max(ZERO, ucc + Decimal(pool.adjustments) - expensed)
    regular = cents(base * Decimal(found.rate) / HUNDRED)
    return min(year.prorate(regular) + expensed, ucc)


# ---- recapture and terminal loss (I-03-T10) ------------------------------------------------------


def class_emptied(organisation: Any, class_no: str, start: dt.date, end: dt.date) -> bool:
    """Whether the register held property of the class and none of it is left at ``end``."""
    with org_context(organisation):
        had = FixedAsset.objects.filter(
            deleted_at__isnull=True,
            status__in=(AssetStatus.REGISTERED, AssetStatus.DISPOSED),
            cca_class__class_no=class_no,
            in_service_date__lte=end,
        ).exists()
    return had and not held_assets(organisation, class_no, start, end)


def year_end_result(organisation: Any, tax_year: int, pool: CCAPool) -> tuple[Decimal, Decimal]:
    """(recapture, terminal loss) of the pool at the year end (module docstring)."""
    from .cca_claims import year_dates

    ucc = pool.ucc_before_cca
    if ucc < 0:
        return -ucc, ZERO
    start, end = year_dates(organisation, tax_year)
    if ucc > 0 and class_emptied(organisation, pool.class_no, start, end):
        return ZERO, ucc
    return ZERO, ZERO


def year_is_posted(organisation: Any, tax_year: int) -> bool:
    from .cca_claims import claim_set_of

    claims = claim_set_of(organisation, tax_year)
    return claims is not None and claims.status == ClaimStatus.POSTED


def apply_flows(pool: CCAPool, flows: ClassFlows) -> None:
    """Write the class's flows and adjustment to the pool."""
    pool.additions = cents(flows.additions)
    pool.dispositions = cents(flows.dispositions)
    pool.adjustments = flows.adjustment


def compute_pools(organisation: Any, tax_year: int) -> list[CCAPool]:
    """Compute the year's pools from the register (module docstring); returns them in class
    order. Nothing changes in a posted year or on an entered pool."""
    from .cca_claims import roll_forward, year_pools
    from .cca_posting import closing_ucc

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
            pool.recapture, pool.terminal_loss = year_end_result(organisation, tax_year, pool)
            if pool.recapture or pool.terminal_loss:  # the class closes at the year end: no CCA
                pool.max_cca = pool.claim = ZERO
            else:
                pool.max_cca = max_cca(organisation, tax_year, pool, found)
                if Decimal(pool.claim) > pool.max_cca:  # a lower maximum brings the claim down
                    pool.claim = pool.max_cca
            pool.closing_ucc = closing_ucc(pool)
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
    "aii_factor",
    "capital_cost",
    "class_emptied",
    "compute_pools",
    "half_year_adjustment",
    "has_register_flows",
    "immediate_expensing_limit",
    "max_cca",
    "year_end_result",
]
