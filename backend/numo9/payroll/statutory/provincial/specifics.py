"""Province-specific items of the provincial tax (N-04-T13 … T15).

Each item reads its figures from the edition (``PayrollConstants.provincial``); a province has an
item when the edition carries its figures. The generic engine (``generic``) calls:

- ``claim_amount`` — *TCP*, the provincial claim amount;
- ``supplemental_credit`` — *K5P*;
- ``adjustments`` — *V1* (surtax), *V2* (health premium) and *S* (tax reduction) on *T4*;
- ``labour_credit`` — *LCP*.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

from ..dto import ZERO, floor0
from ..trace import money, number
from .common import Work, figure, formula, optional

#: ``Deductions.extra`` key — Ontario tax reduction: dependants claimed on the TD1ON (children
#: under 19 and dependants with a disability), a count (T4127 factor Y = count × amount).
EXTRA_ON_DEPENDANTS = "on_tax_reduction_dependants"
#: Health premium tiers the edition may carry (``health_premium_*_1`` … ``_5``).
HEALTH_PREMIUM_TIERS = range(1, 6)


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


def surtax(work: Work, t4: Decimal) -> Decimal:
    """*V1* — the surtax on basic provincial tax (Ontario): rate 1 × (T4 − threshold 1) +
    rate 2 × (T4 − threshold 2), each part 0 below its threshold. Applies where the edition
    carries the province's ``surtax_*`` figures."""
    constants = work.constants
    threshold_1 = optional(constants, "surtax_threshold_1")
    if threshold_1 is None:
        return ZERO
    rate_1 = figure(constants, "surtax_rate_1")
    value = rate_1 * floor0(t4 - threshold_1)
    working = f"{number(rate_1)} × max(0, {money(t4)} − {money(threshold_1)})"
    threshold_2 = optional(constants, "surtax_threshold_2")
    if threshold_2 is not None:
        rate_2 = figure(constants, "surtax_rate_2")
        value += rate_2 * floor0(t4 - threshold_2)
        working += f" + {number(rate_2)} × max(0, {money(t4)} − {money(threshold_2)})"
    return work.add("V1", value, formula("V1", "provincial surtax"), working=working)


def health_premium(work: Work) -> Decimal:
    """*V2* — the Ontario Health Premium on taxable income *A*: in the highest tier whose
    threshold *A* exceeds, the lesser of the tier's maximum and the previous tier's maximum +
    rate × (A − threshold); 0 at or below the first threshold. Applies where the edition carries
    the ``health_premium_*`` tiers (not reduced by *S*)."""
    constants = work.constants
    if optional(constants, "health_premium_threshold_1") is None:
        return ZERO
    a = work.details["A"]
    previous_max = ZERO
    value = ZERO
    working = f"{money(a)} ≤ {money(figure(constants, 'health_premium_threshold_1'))}"
    for tier in HEALTH_PREMIUM_TIERS:
        threshold = optional(constants, f"health_premium_threshold_{tier}")
        if threshold is None or a <= threshold:
            break
        rate = figure(constants, f"health_premium_rate_{tier}")
        tier_max = figure(constants, f"health_premium_max_{tier}")
        value = min(tier_max, previous_max + rate * (a - threshold))
        working = (
            f"min({money(tier_max)}, {money(previous_max)} + {number(rate)} × "
            f"({money(a)} − {money(threshold)}))"
        )
        previous_max = tier_max
    return work.add("V2", value, formula("V2", "Ontario Health Premium"), working=working)


def ontario_reduction(work: Work, t4: Decimal, v1: Decimal) -> Decimal:
    """*S* (Ontario) — the lesser of T4 + V1 and 2 × (basic amount + Y) − (T4 + V1), 0 if
    negative; Y = dependants claimed × the amount per dependant."""
    constants = work.constants
    basic = figure(constants, "tax_reduction_basic")
    dependants = work.input_amount(EXTRA_ON_DEPENDANTS)
    y = ZERO
    if dependants:
        per_dependant = figure(constants, "tax_reduction_dependant")
        y = work.add(
            "Y",
            dependants * per_dependant,
            formula("Y", "tax reduction for dependants"),
            working=f"{number(dependants)} × {money(per_dependant)}",
        )
    tax = t4 + v1
    value = floor0(min(tax, 2 * (basic + y) - tax))
    return work.add(
        "S",
        value,
        formula("S", "Ontario tax reduction"),
        working=(f"max(0, min({money(tax)}, 2 × ({money(basic)} + {money(y)}) − {money(tax)}))"),
    )


def income_tested_reduction(work: Work, t4: Decimal, v1: Decimal) -> Decimal:
    """*S* (British Columbia) — the lesser of T4 and the basic reduction, which falls by rate ×
    (A − threshold) above the threshold, down to 0."""
    constants = work.constants
    basic = figure(constants, "tax_reduction_basic")
    threshold = figure(constants, "tax_reduction_threshold")
    rate = figure(constants, "tax_reduction_rate")
    a = work.details["A"]
    if a <= threshold:
        allowed = basic
        working = f"min({money(t4)}, {money(basic)})"
    else:
        allowed = floor0(basic - (a - threshold) * rate)
        working = (
            f"min({money(t4)}, max(0, {money(basic)} − ({money(a)} − {money(threshold)}) × "
            f"{number(rate)}))"
        )
    return work.add(
        "S", min(t4, allowed), formula("S", "provincial tax reduction"), working=working
    )


Reduction = Callable[[Work, Decimal, Decimal], Decimal]

#: *S* formulas by province (the figures are data; the shape of the formula is the province's).
REDUCTIONS: dict[str, Reduction] = {
    "ON": ontario_reduction,
    "BC": income_tested_reduction,
}


def adjustments(work: Work, t4: Decimal) -> tuple[Decimal, Decimal, Decimal]:
    """(*V1*, *V2*, *S*) on the basic provincial tax *T4*."""
    v1 = surtax(work, t4)
    v2 = health_premium(work)
    reduction = REDUCTIONS.get(work.province)
    s = reduction(work, t4, v1) if reduction is not None else ZERO
    return v1, v2, s


def labour_credit(work: Work) -> Decimal:
    """*LCP* — none in the generic part."""
    return ZERO
