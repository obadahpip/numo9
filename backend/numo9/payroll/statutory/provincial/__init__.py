"""Provincial / territorial and Quebec income tax (N-04-T12 … T16, ADR-0016).

``provincial_tax(inputs, constants, contributions, federal, trace) -> ProvincialTax`` is what the
engine calls after the federal tax (the signature and the DTOs are fixed by ADR-0016):

- provinces and territories other than Quebec — CRA T4127 Option 1 (``generic``: *T4* = V × A −
  KP − K1P − K2P − K3P − K4P, then *T2* = T4 + V1 + V2 − S − LCP with the province-specific items
  of ``specifics``); *A* is the federal ``federal.a``;
- Quebec — Revenu Québec TP-1015.F (code ``quebec_tax``);
- every figure from the edition (``constants.provincial_brackets`` / ``constants.provincial``),
  every variable written to ``trace`` under step ``provincial``, *T2* annual and the per-pay
  amount rounded with ``dto.cents``; the variables in ``ProvincialTax.details``.
"""

from __future__ import annotations

from numo9.payroll.constants import PayrollConstants
from numo9.payroll.jurisdictions import QUEBEC

from ..dto import QUEBEC_TAX, ZERO, CalcInput, Contributions, FederalTax, ProvincialTax
from ..trace import PROVINCIAL, Trace
from . import generic
from .common import Work

PENDING = "payroll.calc.provincial_pending"
FORMULA = "T4127 Option 1 — T2 (annual provincial tax)"


def provincial_tax(
    inputs: CalcInput,
    constants: PayrollConstants,
    contributions: Contributions,
    federal: FederalTax,
    trace: Trace,
) -> ProvincialTax:
    """The provincial (or Quebec) income tax of the period (module docstring)."""
    if inputs.province == QUEBEC:
        trace.add(PROVINCIAL, "T2", ZERO, FORMULA, note=PENDING)
        return ProvincialTax(jurisdiction=QUEBEC, code=QUEBEC_TAX, warnings=(PENDING,))
    return generic.calculate(Work(inputs, constants, contributions, federal, trace))
