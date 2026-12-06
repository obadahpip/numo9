"""Province-specific items of the provincial tax (N-04-T13 … T15).

Each item reads its figures from the edition (``PayrollConstants.provincial``); a province has an
item when the edition carries its figures. The generic engine (``generic``) calls:

- ``claim_amount`` — *TCP*, the provincial claim amount, with the basic personal amount phased out
  by income where the edition says so (Manitoba *BPAMB*, Yukon *BPAYT*);
- ``supplemental_credit`` — *K5P* (Alberta);
- ``adjustments`` — *V1* (surtax: Ontario, or any province with ``surtax_*`` figures), *V2*
  (health premium: Ontario) and *S* (tax reduction: Ontario, British Columbia, or a low-income
  reduction of any province with ``low_income_*`` figures) on *T4*;
- ``labour_credit`` — *LCP* (MB, NB, NS, SK).

T4127 January 2026 has no surtax, low-income reduction or income-tested basic amount for Nova
Scotia, Newfoundland and Labrador or Prince Edward Island (PE's surtax ended in 2024; NS's
income-tested basic amount in 2025): their editions carry none, and they get these items as soon
as an edition carries the figures.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

from ..dto import ZERO, cents, floor0
from ..trace import money, number
from .common import Work, figure, formula, optional

#: ``Deductions.extra`` key — Ontario tax reduction: dependants claimed on the TD1ON (children
#: under 19 and dependants with a disability), a count (T4127 factor Y = count × amount).
EXTRA_ON_DEPENDANTS = "on_tax_reduction_dependants"
#: ``Deductions.extra`` key — LSVCC shares acquired in the year for the provincial credit (LCP).
EXTRA_LSVCC = "lsvcc_provincial"
#: Health premium tiers the edition may carry (``health_premium_*_1`` … ``_5``).
HEALTH_PREMIUM_TIERS = range(1, 6)


def phased_basic_amount(work: Work, bpa: Decimal) -> Decimal | None:
    """The basic personal amount after its phase-out by net income (Manitoba *BPAMB*, Yukon
    *BPAYT* — the federal *BPAF* shape): bpa up to the start, bpa_min from the end, in between
    bpa − (NI − start) × (bpa − bpa_min) ÷ (end − start), rounded to the cent. ``None`` where the
    edition has no phase-out for the province. NI = the federal NI (A + HD)."""
    constants = work.constants
    start = optional(constants, "bpa_phaseout_start")
    if start is None:
        return None
    end = figure(constants, "bpa_phaseout_end")
    low = figure(constants, "bpa_min")
    federal = work.federal
    ni = federal.ni if federal.ni else floor0(federal.a) + work.inputs.deductions.prescribed_zone
    work.add("NI", ni, formula("NI", "net income for the basic personal amount"))
    if ni <= start:
        value, working = bpa, f"{money(ni)} ≤ {money(start)}"
    elif ni >= end:
        value, working = low, f"{money(ni)} ≥ {money(end)}"
    else:
        value = cents(bpa - (ni - start) * (bpa - low) / (end - start))
        working = (
            f"{money(bpa)} − ({money(ni)} − {money(start)}) × ({money(bpa)} − {money(low)}) ÷ "
            f"({money(end)} − {money(start)})"
        )
    return work.add(
        "BPAP", value, formula("BPAP", "provincial basic personal amount"), working=working
    )


def claim_amount(work: Work) -> Decimal:
    """*TCP* — the claim amount of the provincial TD1 (the basic personal amount by default).
    Where the province's basic amount is phased out by income (data) and the claim is the full
    basic amount (no form, or claim code 1), the phased amount is used instead (T4127)."""
    claim = work.inputs.td1.provincial
    tcp = claim.tc
    working = money(tcp)
    bpa = work.constants.provincial_bpa
    if claim.defaulted or tcp == bpa:
        phased = phased_basic_amount(work, bpa)
        if phased is not None and phased != tcp:
            tcp = phased
            working = f"BPAP {money(phased)} (claim {money(claim.tc)})"
    return work.add(
        "TCP",
        tcp,
        formula("TCP", "provincial claim amount"),
        working=working,
        note="people.td1.missing" if claim.defaulted else "",
    )


def supplemental_credit(work: Work, k1p: Decimal, k2p: Decimal) -> Decimal:
    """*K5P* — the provincial supplemental credit (Alberta): (K1P + K2P − threshold) × rate, 0 if
    negative. Applies where the edition carries the province's ``supplemental_credit_*``."""
    constants = work.constants
    threshold = optional(constants, "supplemental_credit_threshold")
    if threshold is None:
        return ZERO
    rate = figure(constants, "supplemental_credit_rate")
    return work.add(
        "K5P",
        floor0((k1p + k2p - threshold) * rate),
        formula("K5P", "provincial supplemental credit"),
        working=f"max(0, ({money(k1p)} + {money(k2p)} − {money(threshold)}) × {number(rate)})",
    )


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


def _income_tested(work: Work, tax: Decimal, codes: tuple[str, str, str], label: str) -> Decimal:
    """The lesser of ``tax`` and a reduction that falls by rate × (A − threshold) above the
    threshold, down to 0 — ``codes`` = (basic, threshold, rate) figure codes."""
    constants = work.constants
    basic, threshold, rate = (figure(constants, code) for code in codes)
    a = work.details["A"]
    if a <= threshold:
        allowed = basic
        working = f"min({money(tax)}, {money(basic)})"
    else:
        allowed = floor0(basic - (a - threshold) * rate)
        working = (
            f"min({money(tax)}, max(0, {money(basic)} − ({money(a)} − {money(threshold)}) × "
            f"{number(rate)}))"
        )
    return work.add("S", min(tax, allowed), formula("S", label), working=working)


def income_tested_reduction(work: Work, t4: Decimal, v1: Decimal) -> Decimal:
    """*S* (British Columbia) — the lesser of T4 (+ V1) and the basic reduction, which falls by
    rate × (A − threshold) above the threshold, down to 0."""
    return _income_tested(
        work,
        t4 + v1,
        ("tax_reduction_basic", "tax_reduction_threshold", "tax_reduction_rate"),
        "provincial tax reduction",
    )


def low_income_reduction(work: Work, t4: Decimal, v1: Decimal) -> Decimal:
    """*S* for any other province whose edition carries a low-income reduction
    (``low_income_reduction`` / ``_threshold`` / ``_rate``) — same shape as BC's."""
    return _income_tested(
        work,
        t4 + v1,
        ("low_income_reduction", "low_income_threshold", "low_income_rate"),
        "provincial low-income tax reduction",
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
    if reduction is None and optional(work.constants, "low_income_reduction") is not None:
        reduction = low_income_reduction
    s = reduction(work, t4, v1) if reduction is not None else ZERO
    return v1, v2, s


def labour_credit(work: Work) -> Decimal:
    """*LCP* — the provincial labour-sponsored funds credit: the lesser of the maximum and rate ×
    the shares acquired in the year (input ``Deductions.extra["lsvcc_provincial"]``, else the
    federal LSVCC amount ``Deductions.lsvcc``). Applies where the edition carries the province's
    ``lcp_rate`` / ``lcp_max`` (MB, NB, NS, SK in 2026)."""
    constants = work.constants
    rate = optional(constants, "lcp_rate")
    if rate is None:
        return ZERO
    shares = work.input_amount(EXTRA_LSVCC) or work.inputs.deductions.lsvcc
    if not shares:
        return ZERO
    maximum = figure(constants, "lcp_max")
    return work.add(
        "LCP",
        min(maximum, rate * shares),
        formula("LCP", "provincial labour-sponsored funds credit"),
        working=f"min({money(maximum)}, {number(rate)} × {money(shares)})",
    )
