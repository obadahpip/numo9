"""The statutory engine (N-04, ADR-0016).

``calculate_line(inputs, constants)`` → ``CalcResult`` — pure: the contributions (CPP / QPP and
the second additional contribution, EI, QPIP), the federal tax and the provincial tax (the seam
``provincial.provincial_tax``), each step writing its variables to one ``Trace`` — or, for a
non-periodic payment in a bonus-method run, ``bonus.calculate`` (N-04-T17); either result goes
through ``rounding.finalize`` (N-04-T18: every per-pay amount to the cent, none negative).

``apply_statutory(run, line)`` — the pay-run calculator, registered in
``numo9.payroll.runs.CALCULATORS`` **after** the N-03 calculators (pay items → employer
contributions → bases), so it reads the line's bases as just recorded:

- reversal runs are left alone (they negate the original's items);
- the line's previously generated statutory items (codes ``OWNED_CODES``, not typed by a
  person) are replaced by ``CalcResult.items()``, and ``PayRunLine.trace`` stores
  ``CalcResult.as_dict()`` (results + trace) for "Explain this deduction";
- when no edition of the pay date's tax year is in force (``PayrollError`` from N-01
  ``constants_for``), the line is not calculated: its items stay as they are and its trace says
  ``payroll.calc.no_edition`` (the pre-flight should block such a run — integration note).
"""

from __future__ import annotations

from typing import Any

from numo9.payroll.constants import PayrollConstants

from .dto import CalcInput, CalcResult, Contributions
from .ei import ei_premium, qpip_premium
from .federal import federal_tax
from .pension import base_contribution, plan_step, second_contribution, second_step
from .rounding import finalize
from .trace import Trace

#: Item codes the engine generates (and replaces at every calculation). ``income_tax`` is the
#: single tax code used before N-04; a generated one is replaced by federal / provincial tax.
OWNED_CODES: frozenset[str] = frozenset(
    {
        "cpp",
        "cpp2",
        "qpp",
        "qpp2",
        "ei",
        "qpip",
        "income_tax",
        "federal_tax",
        "provincial_tax",
        "quebec_tax",
        "cpp_employer",
        "cpp2_employer",
        "qpp_employer",
        "qpp2_employer",
        "ei_employer",
        "qpip_employer",
    }
)
NO_EDITION = "payroll.calc.no_edition"


def contributions(inputs: CalcInput, constants: PayrollConstants, trace: Trace) -> Contributions:
    base = base_contribution(inputs, constants, trace)
    second = second_contribution(inputs, constants, trace)
    ei = ei_premium(inputs, constants, trace)
    qpip = qpip_premium(inputs, constants, trace)
    reached = [
        step
        for step, amount in (
            (plan_step(constants), base),
            (second_step(constants), second),
            ("ei", ei),
            ("qpip", qpip),
        )
        if amount.max_reached
    ]
    return Contributions(
        plan=constants.pension.plan,
        pension=base.employee,
        pension2=second.employee,
        ei=ei.employee,
        ei_employer=ei.employer,
        qpip=qpip.employee,
        qpip_employer=qpip.employer,
        pension_employer=base.employer,
        pension2_employer=second.employer,
        maxima_reached=tuple(reached),
    )


def calculate_line(inputs: CalcInput, constants: PayrollConstants) -> CalcResult:
    """The statutory deductions of one line (module docstring)."""
    from . import bonus, provincial

    if bonus.applies(inputs):  # a non-periodic payment in a bonus-method run (N-04-T17)
        return finalize(bonus.calculate(inputs, constants))
    trace = Trace(constants.edition_id, constants.edition_name)
    paid = contributions(inputs, constants, trace)
    federal = federal_tax(inputs, constants, paid, trace)
    province = provincial.provincial_tax(inputs, constants, paid, federal, trace)
    warnings = tuple(dict.fromkeys([*inputs.warnings, *province.warnings]))
    return finalize(
        CalcResult(
            inputs=inputs,
            contributions=paid,
            federal=federal,
            provincial=province,
            trace=trace,
            edition_id=constants.edition_id,
            edition_name=constants.edition_name,
            warnings=warnings,
        )
    )


# ---- the pay-run calculator ----------------------------------------------------------------------


def apply_statutory(run: Any, line: Any) -> None:
    """The calculator (module docstring)."""
    from numo9.payroll.models import PayrollError, PayRunItem, PayRunType

    from .inputs import assemble, province_of, run_constants

    if run.run_type == PayRunType.REVERSAL:
        return
    try:
        constants = run_constants(run, province_of(run, line))
    except PayrollError as error:
        line.trace = {
            "status": "not_calculated",
            "reason": NO_EDITION,
            "message": " ".join(str(m) for m in error.messages),
        }
        line.save(update_fields=["trace", "updated_at"])
        return
    result = calculate_line(assemble(run, line, constants=constants), constants)
    # By line id, not through the related manager: a plain indexed DELETE (N-04-T19 timing).
    PayRunItem.objects.filter(line_id=line.pk, code__in=OWNED_CODES, manual=False).delete()
    PayRunItem.objects.bulk_create(
        [
            PayRunItem(
                organisation_id=line.organisation_id,
                line=line,
                kind=kind,
                code=code,
                amount=amount,
                sort=sort,
            )
            for sort, (kind, code, amount) in enumerate(result.items(), start=100)
        ]
    )
    line.trace = {"status": "calculated", **result.as_dict()}
    line.save(update_fields=["trace", "updated_at"])
