"""Quebec income tax of the period — Revenu Québec TP-1015.F (N-04-T16).

Quebec employment: CRA's provincial factor T2 doesn't apply (T4127); Quebec tax is withheld by
Revenu Québec's formula, item code ``quebec_tax``:

- *G* — the period's remuneration subject to Quebec tax (``gross.taxable_provincial``, before
  the pre-tax deductions);
- *F* — the period's deductions that reduce Quebec taxable income (RPP / RRSP / PRPP and the
  other pre-tax items N-03 marks as reducing it: ``rpp_rrsp_provincial`` +
  ``union_dues_provincial``);
- *H* — the deduction for workers: the lesser of rate × G and the annual maximum ÷ P
  (``worker_deduction_rate`` / ``worker_deduction_max`` of the edition);
- *CSA* — the deduction for the additional QPP contributions of the period: the first additional
  part of the QPP contribution (C × (rate − base rate) ÷ rate) plus the second additional
  contribution (QPP2);
- *J*, *J1* — annual deductions claimed on the TP-1015.3 and authorised by Revenu Québec (inputs
  ``Deductions.extra["quebec_annual_deductions"]`` / ``["quebec_authorised_deductions"]``);
- *I* = P × (G − F − H − CSA) − J − J1, 0 if negative;
- *T*, *K* — the rate and constant of *I*'s bracket (the edition's QC brackets);
- *E* — the personal tax credit amounts of the TP-1015.3 (the provincial claim; the basic
  personal amount when no form is on file); *K1* — other credits authorised (input
  ``["quebec_authorised_credits"]``);
- *Y* = T × I − K − K1 − (lowest rate × E), 0 if negative;
- the tax of the period = Y ÷ P, rounded to the cent, plus the additional tax asked on the
  TP-1015.3 (input ``["quebec_additional_tax"]``, per pay).

Every figure comes from the edition's Quebec rows (Revenu Québec data, flagged "client to
confirm"); the credit rate is the lowest Quebec rate.
"""

from __future__ import annotations

from types import MappingProxyType

from ..dto import QUEBEC_TAX, ZERO, ProvincialTax, cents, floor0
from ..rounding import money_out
from ..trace import money, number
from .common import TP1015, Work, bracket_for, figure, formula, lowest_rate, missing

EXTRA_J = "quebec_annual_deductions"
EXTRA_J1 = "quebec_authorised_deductions"
EXTRA_K1 = "quebec_authorised_credits"
EXTRA_ADDITIONAL = "quebec_additional_tax"

NOT_WITHHELD = "payroll.calc.tax_not_withheld"
TD1_EXEMPT = "payroll.calc.provincial_td1_exempt"


def _f(variable: str, label: str) -> str:
    return formula(variable, label, TP1015)


def no_tax(work: Work, reason: str) -> ProvincialTax:
    work.note("Y", ZERO, _f("Y", "annual Quebec tax"), reason)
    return ProvincialTax(
        jurisdiction=work.province, code=QUEBEC_TAX, details=MappingProxyType({"Y": ZERO})
    )


def calculate(work: Work) -> ProvincialTax:
    """The Quebec income tax of the period (module docstring)."""
    inputs = work.inputs
    if not inputs.exemptions.withhold_tax:
        return no_tax(work, NOT_WITHHELD)
    if inputs.td1.provincial.exempt:
        return no_tax(work, TD1_EXEMPT)
    constants = work.constants
    p = work.periods
    lowest = lowest_rate(constants)
    g = work.add("G", inputs.gross.taxable_provincial, _f("G", "remuneration of the period"))
    deductions = inputs.deductions
    f = work.add(
        "F",
        deductions.rpp_rrsp_provincial + deductions.union_dues_provincial,
        _f("F", "deductions of the period"),
        working=f"{money(deductions.rpp_rrsp_provincial)} + "
        f"{money(deductions.union_dues_provincial)}",
    )
    rate = figure(constants, "worker_deduction_rate")
    maximum = figure(constants, "worker_deduction_max")
    h = work.add(
        "H",
        min(rate * g, maximum / p),
        _f("H", "deduction for workers"),
        working=f"min({number(rate)} × {money(g)}, {money(maximum)} ÷ {number(p)})",
    )
    plan = constants.pension
    if plan.base_rate is None:
        raise missing(constants, f"{plan.plan} base_rate", provincial=False)
    c = work.contributions.pension
    c2 = work.contributions.pension2
    csa = work.add(
        "CSA",
        c * (plan.rate - plan.base_rate) / plan.rate + c2,
        _f("CSA", "deduction for additional QPP contributions"),
        working=(
            f"{money(c)} × ({number(plan.rate)} − {number(plan.base_rate)}) ÷ "
            f"{number(plan.rate)} + {money(c2)}"
        ),
    )
    j = work.input_amount(EXTRA_J)
    j1 = work.input_amount(EXTRA_J1)
    if j:
        work.add("J", j, _f("J", "annual deductions (TP-1015.3)"))
    if j1:
        work.add("J1", j1, _f("J1", "annual deductions authorised by Revenu Québec"))
    npa = inputs.non_periodic_annual_provincial
    if npa:
        work.add("B_annual", npa, _f("B", "non-periodic payments added to I (bonus method)"))
    i = work.add(
        "I",
        floor0(p * (g - f - h - csa) + npa - j - j1),
        _f("I", "annual taxable income"),
        working=(
            f"{number(p)} × ({money(g)} − {money(f)} − {money(h)} − {money(csa)})"
            + (f" + {money(npa)}" if npa else "")
            + f" − {money(j)} − {money(j1)}"
        ),
    )
    bracket = bracket_for(constants.provincial_brackets, i)
    t = work.add("T", bracket.rate, _f("T", "Quebec rate for I"))
    k = work.add("K", bracket.constant, _f("K", "Quebec constant for I"))
    claim = inputs.td1.provincial
    e = work.add(
        "E",
        claim.tc,
        _f("E", "personal tax credit amounts (TP-1015.3)"),
        working=money(claim.tc),
        note="people.td1.missing" if claim.defaulted else "",
    )
    k1 = work.input_amount(EXTRA_K1)
    if k1:
        work.add("K1", k1, _f("K1", "other credits authorised by Revenu Québec"))
    y = work.add(
        "Y",
        floor0(t * i - k - k1 - lowest * e),
        _f("Y", "annual Quebec tax"),
        working=(
            f"{number(t)} × {money(i)} − {money(k)} − {money(k1)} − {number(lowest)} × {money(e)}"
        ),
    )
    per_period = work.add(
        "Y/P",
        cents(y / p),
        _f("Y/P", "Quebec tax of the period, rounded to the cent"),
        working=f"{money(y)} ÷ {inputs.periods}",
    )
    additional = money_out(work.input_amount(EXTRA_ADDITIONAL))
    if additional:
        work.add("L", additional, _f("L", "additional tax per pay (TP-1015.3)"))
    return ProvincialTax(
        jurisdiction=work.province,
        code=QUEBEC_TAX,
        t2=y,
        per_period=per_period,
        additional=additional,
        details=MappingProxyType(dict(work.details)),
    )
