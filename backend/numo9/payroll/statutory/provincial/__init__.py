"""Provincial / territorial and Quebec income tax (N-04-T12 … T16, ADR-0016).

``provincial_tax(inputs, constants, contributions, federal, trace) -> ProvincialTax`` is what the
engine calls after the federal tax (the signature and the DTOs are fixed by ADR-0016):

- provinces and territories other than Quebec — CRA T4127 Option 1 (``generic``: *T4* = V × A −
  KP − K1P − K2P − K3P − K4P, then *T2* = T4 + V1 + V2 − S − LCP with the province-specific items
  of ``specifics``); *A* is the federal ``federal.a``;
- Quebec — Revenu Québec TP-1015.F (``quebec``: code ``quebec_tax``, with the TP-1015.3 claim);
- every figure from the edition (``constants.provincial_brackets`` / ``constants.provincial``),
  every variable written to ``trace`` under step ``provincial``, *T2* annual and the per-pay
  amount rounded with ``dto.cents``; the variables in ``ProvincialTax.details``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from numo9.payroll.jurisdictions import QUEBEC

if TYPE_CHECKING:  # the package imports no models: import-linter's find_spec loads it unbooted
    from numo9.payroll.constants import PayrollConstants

    from ..dto import CalcInput, Contributions, FederalTax, ProvincialTax
    from ..trace import Trace


def provincial_tax(
    inputs: CalcInput,
    constants: PayrollConstants,
    contributions: Contributions,
    federal: FederalTax,
    trace: Trace,
) -> ProvincialTax:
    """The provincial (or Quebec) income tax of the period (module docstring)."""
    from . import generic, quebec
    from .common import Work

    work = Work(inputs, constants, contributions, federal, trace)
    if inputs.province == QUEBEC:
        return quebec.calculate(work)
    return generic.calculate(work)
