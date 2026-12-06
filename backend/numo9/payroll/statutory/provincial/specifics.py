"""Province-specific items of the provincial tax (N-04-T13 … T15).

Each item reads its figures from the edition (``PayrollConstants.provincial``); a province has an
item when the edition carries its figures. The generic engine (``generic``) calls:

- ``claim_amount`` — *TCP*, the provincial claim amount;
- ``supplemental_credit`` — *K5P*;
- ``adjustments`` — *V1* (surtax), *V2* (health premium) and *S* (tax reduction) on *T4*;
- ``labour_credit`` — *LCP*.
"""

from __future__ import annotations

from decimal import Decimal

from ..dto import ZERO
from ..trace import money
from .common import Work, formula


def claim_amount(work: Work) -> Decimal:
    """*TCP* — the claim amount of the provincial TD1 (the basic personal amount by default)."""
    claim = work.inputs.td1.provincial
    return work.add(
        "TCP",
        claim.tc,
        formula("TCP", "provincial claim amount"),
        working=money(claim.tc),
        note="people.td1.missing" if claim.defaulted else "",
    )


def supplemental_credit(work: Work, k1p: Decimal, k2p: Decimal) -> Decimal:
    """*K5P* — none in the generic part."""
    return ZERO


def adjustments(work: Work, t4: Decimal) -> tuple[Decimal, Decimal, Decimal]:
    """(*V1*, *V2*, *S*) — none in the generic part."""
    return ZERO, ZERO, ZERO


def labour_credit(work: Work) -> Decimal:
    """*LCP* — none in the generic part."""
    return ZERO
