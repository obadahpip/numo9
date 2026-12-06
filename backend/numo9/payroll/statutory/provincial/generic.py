"""The provincial / territorial tax of the period — the generic part (N-04-T12).

CRA T4127 Option 1, steps 4–6, for every province and territory except Quebec (Revenu Québec,
``quebec``):

- *A* — the annual taxable income of the federal step (``federal.a``; T4127 uses the same *A*);
- *V*, *KP* — the rate and constant of *A*'s bracket in the province's brackets (edition data);
- *TCP* — the provincial claim amount (TD1 of the province, ``inputs.td1.provincial.tc``);
- *K1P* = lowest provincial rate × *TCP*;
- *K2P* = lowest rate × (P × C × base rate ÷ rate, maximum base contribution × PM ÷ 12)
  + lowest rate × (P × EI, maximum EI premium) — the base CPP / QPP and EI credits;
- *K3P* — other provincial credits authorised by a tax services office (annual, input
  ``Deductions.extra["provincial_other_credits"]``);
- *K4P* = lowest rate × the lesser of *A* and the provincial employment amount (Yukon: the
  ``employment_amount`` of the edition; none elsewhere);
- *T4* = V × A − KP − K1P − K2P − K3P − K4P (− K5P), 0 if negative;
- *T2* = T4 + V1 + V2 − S − LCP, 0 if negative; the tax of the period = T2 ÷ P, rounded to the
  cent (ADR-0016 rounding policy).

The province-specific items (*V1*, *V2*, *S*, *K5P*, the basic-amount phase-outs, *LCP*) are in
``specifics``; all of them read their figures from the edition, so a province gets an item by
having its figures in the edition data.
"""

from __future__ import annotations

from decimal import Decimal
from types import MappingProxyType

from ..dto import MONTHS_IN_YEAR, PROVINCIAL_TAX, ZERO, ProvincialTax, cents, floor0
from ..trace import money, number
from . import specifics
from .common import Work, bracket_for, formula, lowest_rate, missing, optional

#: ``Deductions.extra`` key — annual other provincial credits authorised (K3P).
EXTRA_OTHER_CREDITS = "provincial_other_credits"

NOT_WITHHELD = "payroll.calc.tax_not_withheld"
TD1_EXEMPT = "payroll.calc.provincial_td1_exempt"


def no_tax(work: Work, reason: str) -> ProvincialTax:
    work.note("T2", ZERO, formula("T2", "annual provincial tax"), reason)
    return ProvincialTax(
        jurisdiction=work.province,
        code=PROVINCIAL_TAX,
        details=MappingProxyType({"T2": ZERO}),
    )


def k2p(work: Work, lowest: Decimal) -> Decimal:
    """*K2P* — the provincial credits for base CPP / QPP contributions and EI premiums."""
    plan = work.constants.pension
    p = work.periods
    c = work.contributions.pension
    ei = work.contributions.ei
    if plan.base_rate is None:
        raise missing(work.constants, f"{plan.plan} base_rate", provincial=False)
    base_rate = plan.base_rate
    pm = Decimal(work.inputs.exemptions.pensionable_months)
    base_max = cents(base_rate * (plan.ympe - plan.basic_exemption))
    cap = cents(base_max * pm / MONTHS_IN_YEAR)
    pension_part = min(p * c * base_rate / plan.rate, cap)
    ei_part = min(p * ei, work.constants.ei.max_premium)
    value = lowest * pension_part + lowest * ei_part
    return work.add(
        "K2P",
        value,
        formula("K2P", "provincial base CPP / QPP and EI credits"),
        working=(
            f"{number(lowest)} × min({number(p)} × {money(c)} × {number(base_rate)} ÷ "
            f"{number(plan.rate)}, {money(cap)}) + {number(lowest)} × min({number(p)} × "
            f"{money(ei)}, {money(work.constants.ei.max_premium)})"
        ),
    )


def k4p(work: Work, a: Decimal, lowest: Decimal) -> Decimal:
    """*K4P* — the territorial employment credit (Yukon), where the edition has an amount."""
    amount = optional(work.constants, "employment_amount")
    if amount is None:
        return ZERO
    return work.add(
        "K4P",
        lowest * min(a, amount),
        formula("K4P", "provincial / territorial employment credit"),
        working=f"{number(lowest)} × min({money(a)}, {money(amount)})",
    )


def basic_tax(work: Work) -> Decimal:
    """*T4* — the basic provincial / territorial tax of the year."""
    constants = work.constants
    lowest = lowest_rate(constants)
    a = work.add(
        "A",
        floor0(work.federal.a),
        formula("A", "annual taxable income — the federal A"),
        working=money(work.federal.a),
    )
    bracket = bracket_for(constants.provincial_brackets, a)
    v = work.add("V", bracket.rate, formula("V", "provincial rate for A"))
    kp = work.add("KP", bracket.constant, formula("KP", "provincial constant for A"))
    tcp = specifics.claim_amount(work)
    k1p = work.add(
        "K1P",
        lowest * tcp,
        formula("K1P", "provincial personal credits"),
        working=f"{number(lowest)} × {money(tcp)}",
    )
    k2 = k2p(work, lowest)
    k3p = work.input_amount(EXTRA_OTHER_CREDITS)
    if k3p:
        work.add("K3P", k3p, formula("K3P", "other provincial credits authorised"))
    k4 = k4p(work, a, lowest)
    k5p = specifics.supplemental_credit(work, k1p, k2)
    t4 = floor0(v * a - kp - k1p - k2 - k3p - k4 - k5p)
    return work.add(
        "T4",
        t4,
        formula("T4", "basic provincial tax"),
        working=(
            f"{number(v)} × {money(a)} − {money(kp)} − {money(k1p)} − {money(k2)} − "
            f"{money(k3p)} − {money(k4)} − {money(k5p)}"
        ),
    )


def calculate(work: Work) -> ProvincialTax:
    """The provincial / territorial tax of the period (module docstring)."""
    inputs = work.inputs
    if not inputs.exemptions.withhold_tax:
        return no_tax(work, NOT_WITHHELD)
    if inputs.td1.provincial.exempt:
        return no_tax(work, TD1_EXEMPT)
    t4 = basic_tax(work)
    v1, v2, s = specifics.adjustments(work, t4)
    lcp = specifics.labour_credit(work)
    t2 = work.add(
        "T2",
        floor0(t4 + v1 + v2 - s - lcp),
        formula("T2", "annual provincial tax"),
        working=f"{money(t4)} + {money(v1)} + {money(v2)} − {money(s)} − {money(lcp)}",
    )
    per_period = work.add(
        "T2/P",
        cents(t2 / work.periods),
        formula("T2/P", "provincial tax of the period, rounded to the cent"),
        working=f"{money(t2)} ÷ {inputs.periods}",
    )
    return ProvincialTax(
        jurisdiction=work.province,
        code=PROVINCIAL_TAX,
        t2=t2,
        per_period=per_period,
        details=MappingProxyType(dict(work.details)),
    )
