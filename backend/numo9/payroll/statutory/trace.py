"""The calculation trace (N-04-T04, ADR-0016).

Every formula writes the variables it works out to a ``Trace`` as it runs: one ``TraceEntry``
per variable — the **step** it belongs to (``inputs``, ``cpp``, ``cpp2``, ``qpp``, ``qpp2``,
``ei``, ``qpip``, ``federal``, ``provincial``), the T4127 **variable** name (``PI``, ``C``,
``A``, ``K2``, ``T1`` …), its **value**, the **formula** reference, the **edition** the figures
come from, and optionally the substituted **working** (``0.0595 × (2,615.38 − 134.62)``) and a
**note** (a message code such as ``payroll.calc.cpp_max_reached``).

``Trace.to_json()`` is plain JSON — decimals as text with a type tag, never floats — and
``Trace.from_json()`` rebuilds the trace exactly, so the trace stored with a pay-run line
(``PayRunLine.trace``) answers "Explain this deduction" (N-04-T24/T25) without recomputing.

**Stable interface** (ADR-0016): entries only gain optional fields.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

Value = Decimal | str | int | bool | None

# Steps (the groups of the Explain drawer).
INPUTS = "inputs"
CPP = "cpp"
CPP2 = "cpp2"
QPP = "qpp"
QPP2 = "qpp2"
EI = "ei"
QPIP = "qpip"
FEDERAL = "federal"
PROVINCIAL = "provincial"
BONUS = "bonus"  # the bonus method (N-04-T17)
STEPS: tuple[str, ...] = (INPUTS, CPP, CPP2, QPP, QPP2, EI, QPIP, FEDERAL, PROVINCIAL, BONUS)


def _type_of(value: Value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, Decimal):
        return "decimal"
    if isinstance(value, int):
        return "int"
    return "text"


def _encode(value: Value) -> Any:
    if isinstance(value, Decimal):
        return format(value, "f")
    return value


def _decode(kind: str, raw: Any) -> Value:
    if kind == "decimal":
        return Decimal(str(raw))
    if kind == "int":
        return int(raw)
    if kind == "bool":
        return bool(raw)
    if kind == "null":
        return None
    return str(raw)


@dataclass(frozen=True)
class TraceEntry:
    """One variable of the calculation (module docstring)."""

    step: str
    variable: str
    value: Value
    formula: str
    edition: str = ""
    working: str = ""
    note: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "variable": self.variable,
            "value": _encode(self.value),
            "type": _type_of(self.value),
            "formula": self.formula,
            "edition": self.edition,
            "working": self.working,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TraceEntry:
        return cls(
            step=str(data["step"]),
            variable=str(data["variable"]),
            value=_decode(str(data.get("type", "text")), data.get("value")),
            formula=str(data.get("formula", "")),
            edition=str(data.get("edition", "")),
            working=str(data.get("working", "")),
            note=str(data.get("note", "")),
        )


class Trace:
    """The ordered entries of one line's calculation, for one edition."""

    def __init__(self, edition_id: int | None = None, edition_name: str = "") -> None:
        self.edition_id = edition_id
        self.edition_name = edition_name
        self.entries: list[TraceEntry] = []

    def add[V: Value](
        self,
        step: str,
        variable: str,
        value: V,
        formula: str,
        *,
        working: str = "",
        note: str = "",
    ) -> V:
        """Record ``variable`` and return its value (a formula writes ``x = trace.add(…)``)."""
        self.entries.append(
            TraceEntry(step, variable, value, formula, self.edition_name, working, note)
        )
        return value

    def get(self, variable: str, step: str | None = None) -> TraceEntry | None:
        """The last entry of ``variable`` (in ``step`` when given)."""
        for entry in reversed(self.entries):
            if entry.variable == variable and (step is None or entry.step == step):
                return entry
        return None

    def value(self, variable: str, step: str | None = None) -> Value:
        entry = self.get(variable, step)
        return entry.value if entry is not None else None

    def step(self, step: str) -> list[TraceEntry]:
        return [entry for entry in self.entries if entry.step == step]

    def notes(self) -> list[str]:
        return [entry.note for entry in self.entries if entry.note]

    def __iter__(self) -> Iterator[TraceEntry]:
        return iter(self.entries)

    def __len__(self) -> int:
        return len(self.entries)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Trace):
            return NotImplemented
        return (self.edition_id, self.edition_name, self.entries) == (
            other.edition_id,
            other.edition_name,
            other.entries,
        )

    __hash__ = None  # type: ignore[assignment]

    def to_json(self) -> dict[str, Any]:
        return {
            "edition": {"id": self.edition_id, "name": self.edition_name},
            "entries": [entry.as_dict() for entry in self.entries],
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> Trace:
        edition = data.get("edition") or {}
        found = cls(edition.get("id"), str(edition.get("name") or ""))
        found.entries = [TraceEntry.from_dict(row) for row in data.get("entries") or []]
        return found


def money(value: Decimal) -> str:
    """``2615.38`` → ``2,615.38`` for the working text (never parsed back)."""
    return f"{value:,.2f}"


def number(value: Decimal) -> str:
    """A rate or factor as written: ``0.0595``, ``26``."""
    return format(value.normalize(), "f")
