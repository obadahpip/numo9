"""Shared pieces of the provincial engine (N-04-T12): the working state of one calculation,
figure look-ups in the edition and the bracket search.

Every figure comes from the edition's ``PayrollConstants`` (provincial brackets *V* / *KP* and the
named provincial constants) — a missing required figure is named
(``payroll.constants.missing``), never replaced by a number in code (ADR-0015, ADR-0016).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from django.utils.translation import gettext as _

from numo9.payroll.constants import Bracket, PayrollConstants
from numo9.payroll.models import PayrollError

from ..dto import ZERO, CalcInput, Contributions, FederalTax
from ..trace import PROVINCIAL, Trace, Value

#: Formula references written to the trace.
T4127 = "T4127 Option 1"
TP1015 = "Revenu Québec TP-1015.F"


def missing(constants: PayrollConstants, figure: str, *, provincial: bool = True) -> PayrollError:
    """The error for a figure the edition doesn't carry (same message as ``constants``): the
    figure is named with the province (``ON health_premium_rate_1``) unless ``provincial`` is
    false (``CPP base_rate``)."""
    label = f"{constants.jurisdiction} {figure}" if provincial else figure
    return PayrollError.on(
        "edition",
        _("%(edition)s has no %(figure)s.") % {"edition": constants.edition_name, "figure": label},
        "payroll.constants.missing",
    )


def figure(constants: PayrollConstants, code: str) -> Decimal:
    """A required named provincial figure of the edition."""
    value = constants.provincial.get(code)
    if value is None:
        raise missing(constants, code)
    return value


def optional(constants: PayrollConstants, code: str) -> Decimal | None:
    """A named provincial figure, or ``None`` when the edition has none for the province."""
    return constants.provincial.get(code)


def has_all(constants: PayrollConstants, *codes: str) -> bool:
    return all(code in constants.provincial for code in codes)


def bracket_for(brackets: Sequence[Bracket], amount: Decimal) -> Bracket:
    """The bracket ``amount`` falls in: the last one whose lower bound is at or below it (T4127:
    "V / KP — rate and constant for the bracket of A"). ``brackets`` is never empty (an edition
    without brackets for the province is refused by ``lowest_rate`` first)."""
    found = brackets[0]
    for bracket in brackets:
        if amount >= bracket.lower:
            found = bracket
    return found


def lowest_rate(constants: PayrollConstants) -> Decimal:
    """The province's lowest rate — the rate of its first bracket (T4127 K1P, K2P, K4P)."""
    if not constants.provincial_brackets:
        raise missing(constants, "brackets")
    return constants.provincial_brackets[0].rate


@dataclass
class Work:
    """The state of one provincial calculation: its inputs and the variables found so far."""

    inputs: CalcInput
    constants: PayrollConstants
    contributions: Contributions
    federal: FederalTax
    trace: Trace
    details: dict[str, Decimal] = field(default_factory=dict)

    @property
    def periods(self) -> Decimal:
        return Decimal(self.inputs.periods)

    @property
    def province(self) -> str:
        return self.inputs.province

    def add(
        self, variable: str, value: Decimal, formula: str, *, working: str = "", note: str = ""
    ) -> Decimal:
        """Record ``variable`` in the trace (step ``provincial``) and in ``details``."""
        self.details[variable] = value
        self.trace.add(PROVINCIAL, variable, value, formula, working=working, note=note)
        return value

    def note(self, variable: str, value: Value, formula: str, note: str) -> None:
        """A trace entry that isn't a money variable (a flag, a reason)."""
        self.trace.add(PROVINCIAL, variable, value, formula, note=note)

    def input_amount(self, key: str) -> Decimal:
        """A jurisdiction-specific input (``Deductions.extra``), 0 when absent."""
        return Decimal(self.inputs.deductions.extra.get(key, ZERO))


def formula(variable: str, label: str, source: str = T4127) -> str:
    """``T4127 Option 1 — K1P (provincial personal credits)``."""
    return f"{source} — {variable} ({label})"
