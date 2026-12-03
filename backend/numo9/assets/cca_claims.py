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

**Impact** (I-03-T12) — ``impact(organisation, tax_year, claims=None)`` answers the screen's
"effect on net income for tax" panel from the **tax book** (K-07: lines with book ``both`` or
``tax``) over the tax year (``TaxYear``, the claim set's dates when it exists):

- ``ni_before_cca`` — revenue − expenses of the tax year in the tax book, **without** the claim
  set's own journals (source ``assets.cca_claim``: the posted claim and its reversals), plus the
  book amortization that is in the tax book (amortization-subtype accounts — the posting takes it
  out, I-03-T14; I-02 runs post to the accounting book only, so it is usually 0.00);
- ``claim`` — the total of the pools' claims, or of ``claims`` (``{class_no: amount}``: what the
  person is typing, nothing saved) for the classes it names;
- ``ni_after_cca`` = before − claim; ``loss_before`` / ``loss_after`` — the non-capital loss of
  the year before and after the claim (``max(0, −NI)``); ``loss_created`` (the year had no loss
  and the claim makes one) or ``loss_increased`` (the year had a loss: the claim adds to it);
  ``carry_forward`` — the loss carried forward = ``loss_after`` (the I-03-T15 entry);
- ``max_cca``, ``unclaimed`` (max − claim) and ``ucc_carried_forward`` (the pools' stored closing
  UCC) for the panel.

NI 500.00 with a full claim of 1,800.00 → NI after (1,300.00), loss created 1,300.00, carried
forward 1,300.00.

**Optimal to zero tax** (I-03-T13) — ``optimal_claims(ni_before_cca, pools, order=None)``: claim
the least that brings net income for tax to 0, class by class in ``order`` (default: class order,
the grid's) — each class claims ``min(max CCA, what is left of NI before CCA)``, so NI 500.00 with
Class 8 (max 1,000.00) and Class 10 (max 800.00) claims 500.00 + 0.00 and NI after is 0.00; with
no income (NI ≤ 0) every claim is 0. ``optimal_for_class`` is a row's quick button: that class
claims what the other classes' current claims leave. ``optimal(organisation, tax_year, …)`` reads
NI before CCA and the pools (nothing is saved).

The pools' other figures are **stored** (``numo9.assets.cca_models``): this module reads them;
``numo9.assets.cca_compute`` computes them from the register (I-03-T05 …), and
``schedule_pools`` runs it first for an open year.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from dataclasses import dataclass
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


def schedule_pools(organisation: Any, tax_year: int) -> list[CCAPool]:
    """The pools the schedule shows: rolled forward and computed from the register first while the
    year is open (the screen, the Schedule 8 export and the G-07 / G-08 feed read the same pools —
    I-03-T22; the computation, I-03-T05 …)."""
    claims = claim_set_of(organisation, tax_year)
    if claims is None or claims.status != ClaimStatus.POSTED:
        from .cca_compute import compute_pools

        return compute_pools(organisation, tax_year)  # rolls forward first (I-03-T05)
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


# ---- impact (I-03-T12) ---------------------------------------------------------------------------

#: The ledger source of the claim's journals (the posting and, copied, its reversals).
SOURCE_TYPE = "assets.cca_claim"


def money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(Decimal("0.01"))


def year_dates(organisation: Any, tax_year: int) -> tuple[dt.date, dt.date]:
    """The tax year's first and last day: the claim set's when it exists (a short first year),
    else from the organisation's year end."""
    claims = claim_set_of(organisation, tax_year)
    if claims is not None:
        return claims.year_start, claims.year_end
    from .tax_year import TaxYear

    year = TaxYear.of(organisation, tax_year)
    return year.start, year.end


def tax_book_figures(organisation: Any, start: dt.date, end: dt.date) -> tuple[Decimal, Decimal]:
    """(net income, book amortization) of ``start`` … ``end`` in the tax book, without the CCA
    claim's own journals."""
    from django.db.models import Case, F, Sum, Value, When
    from django.db.models.functions import Coalesce

    from numo9.ledger.balances import posted_lines
    from numo9.ledger.models import AccountSubtype, AccountType, Book

    rows = (
        posted_lines(Book.TAX, date_from=start, date_to=end, organisation=organisation)
        .filter(account__type__in=(AccountType.REVENUE, AccountType.EXPENSE))
        .exclude(entry__source_type=SOURCE_TYPE)
    )
    found = rows.aggregate(
        income=Coalesce(Sum(F("credit") - F("debit")), Value(ZERO)),
        amortization=Coalesce(
            Sum(
                Case(
                    When(
                        account__subtype=AccountSubtype.AMORTISATION,
                        then=F("debit") - F("credit"),
                    ),
                    default=Value(ZERO),
                )
            ),
            Value(ZERO),
        ),
    )
    return money(found["income"]), money(found["amortization"])


@dataclass(frozen=True)
class Impact:
    """The effect of the claim on net income for tax (module docstring)."""

    tax_year: int
    year_start: dt.date
    year_end: dt.date
    net_income: Decimal
    book_amortization: Decimal
    ni_before_cca: Decimal
    max_cca: Decimal
    claim: Decimal
    ni_after_cca: Decimal
    loss_before: Decimal
    loss_after: Decimal
    loss_created: Decimal
    loss_increased: Decimal
    carry_forward: Decimal
    unclaimed: Decimal
    ucc_carried_forward: Decimal
    claims: tuple[tuple[str, Decimal], ...]

    @property
    def loss_effect(self) -> str:
        """``creates`` / ``increases`` / ``none`` — the consequence sentence's verb."""
        if self.loss_created > 0:
            return "creates"
        if self.loss_increased > 0:
            return "increases"
        return "none"


def loss_of(net_income: Decimal) -> Decimal:
    return max(ZERO, -net_income)


def impact_of(
    ni_before_cca: Decimal, pools: list[CCAPool], claims: Mapping[str, Decimal] | None = None
) -> dict[str, Any]:
    """The pure part of ``impact``: the figures from NI before CCA and the pools' claims."""
    chosen = tuple(
        (pool.class_no, money(Decimal((claims or {}).get(pool.class_no, pool.claim))))
        for pool in pools
    )
    claim = sum((amount for _class, amount in chosen), ZERO)
    max_cca = sum((Decimal(pool.max_cca) for pool in pools), ZERO)
    ni_after = ni_before_cca - claim
    before, after = loss_of(ni_before_cca), loss_of(ni_after)
    return {
        "ni_before_cca": money(ni_before_cca),
        "max_cca": money(max_cca),
        "claim": money(claim),
        "ni_after_cca": money(ni_after),
        "loss_before": money(before),
        "loss_after": money(after),
        "loss_created": money(after) if before == ZERO else ZERO,
        "loss_increased": money(after - before) if before > ZERO else ZERO,
        "carry_forward": money(after),
        "unclaimed": money(max_cca - claim),
        "ucc_carried_forward": money(sum((Decimal(p.closing_ucc) for p in pools), ZERO)),
        "claims": chosen,
    }


def impact(organisation: Any, tax_year: int, claims: Mapping[str, Decimal] | None = None) -> Impact:
    """The claim's effect on net income for tax (module docstring)."""
    start, end = year_dates(organisation, tax_year)
    net_income, amortization = tax_book_figures(organisation, start, end)
    figures = impact_of(net_income + amortization, year_pools(organisation, tax_year), claims)
    return Impact(
        tax_year=tax_year,
        year_start=start,
        year_end=end,
        net_income=net_income,
        book_amortization=amortization,
        **figures,
    )


# ---- optimal to zero tax (I-03-T13) --------------------------------------------------------------


def ordered(pools: list[CCAPool], order: list[str] | None) -> list[CCAPool]:
    """``pools`` in ``order`` (class numbers; classes it doesn't name follow in class order)."""
    if not order:
        return list(pools)
    rank = {class_no: index for index, class_no in enumerate(order)}
    return sorted(pools, key=lambda pool: (rank.get(pool.class_no, len(rank)), pool.sort_key))


def optimal_claims(
    ni_before_cca: Decimal, pools: list[CCAPool], order: list[str] | None = None
) -> dict[str, Decimal]:
    """Each class's claim that brings NI for tax to 0 (module docstring)."""
    left = max(ZERO, money(ni_before_cca))
    claims: dict[str, Decimal] = {}
    for pool in ordered(pools, order):
        claim = min(money(pool.max_cca), left)
        claims[pool.class_no] = claim
        left -= claim
    return claims


def optimal_for_class(
    ni_before_cca: Decimal,
    pools: list[CCAPool],
    class_no: str,
    claims: Mapping[str, Decimal] | None = None,
) -> Decimal:
    """One class's optimal claim given the other classes' current claims."""
    others = sum(
        (
            money(Decimal((claims or {}).get(pool.class_no, pool.claim)))
            for pool in pools
            if pool.class_no != class_no
        ),
        ZERO,
    )
    target = next(pool for pool in pools if pool.class_no == class_no)
    return min(money(target.max_cca), max(ZERO, money(ni_before_cca) - others))


def optimal(organisation: Any, tax_year: int, order: list[str] | None = None) -> dict[str, Decimal]:
    """The optimal claims of the year's pools (nothing saved)."""
    return optimal_claims(
        impact(organisation, tax_year).ni_before_cca, year_pools(organisation, tax_year), order
    )


__all__ = [
    "SOURCE_TYPE",
    "Impact",
    "claim_set_of",
    "enter_opening",
    "impact",
    "impact_of",
    "optimal",
    "optimal_claims",
    "optimal_for_class",
    "roll_forward",
    "schedule_pools",
    "year_pools",
]
