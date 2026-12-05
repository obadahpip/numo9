"""Account references of ledger formulas stored by id (L-02-T03; ledger functions spec §4).

A code written in a formula — a text literal as the first argument of ``GL``, ``GLBAL`` or ``TB``
(``=GL("5000", …)``) — is stored **by account id**: when the cell is saved the server adds ``a``,
``{code as written: account public id}``, to the stored cell (``bind``). Evaluation resolves the
code through ``a`` first (``resolve``), so renumbering account 5000 to 5010 (C-01) keeps the
value, even when another account later takes code 5000. When a tab is read the formula is shown
with the account's **current** code (``show``: ``"5000"`` → ``"5010"`` inside those literals only,
never in other text), and ``a`` follows.

Ranges (``"5000:5999"``), ``"*"`` and codes coming from other cells are looked up by their current
code. A code that matches no account isn't bound (the function shows ``#N/A`` until it does).
"""

from __future__ import annotations

from typing import Any

from .formula.parser import Binary, Call, Node, ParseError, Percent, Str, Unary
from .formula.workbook import parsed
from .ledger import Chart, ChartAccount

#: Functions whose first argument is an account code or range.
ACCOUNT_FUNCTIONS = frozenset({"GL", "GLBAL", "TB"})
#: Every ledger function (server-only).
LEDGER_FUNCTIONS = frozenset({*ACCOUNT_FUNCTIONS, "GLTAX", "ASSETNBV"})
MAX_REFS = 50


def _calls(node: Node) -> list[Call]:
    found: list[Call] = []
    stack: list[Node] = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, Call):
            found.append(current)
            stack.extend(current.args)
        elif isinstance(current, Unary | Percent):
            stack.append(current.operand)
        elif isinstance(current, Binary):
            stack.extend((current.left, current.right))
    return found


def ledger_calls(formula: str) -> list[Call]:
    """The ledger function calls of a formula (none when it doesn't parse)."""
    node = parsed(formula)
    if isinstance(node, ParseError):
        return []
    return [call for call in _calls(node) if call.name in LEDGER_FUNCTIONS]


def single_code(text: str) -> bool:
    text = text.strip()
    return bool(text) and text != "*" and ":" not in text


def literal_codes(formula: str) -> list[str]:
    """The account codes written as text literals in the formula's GL / GLBAL / TB calls."""
    found: dict[str, None] = {}
    for call in ledger_calls(formula):
        if call.name in ACCOUNT_FUNCTIONS and call.args and isinstance(call.args[0], Str):
            text = call.args[0].value
            if single_code(text):
                found[text] = None
    return list(found)


def has_ledger_calls(cell: Any) -> bool:
    return isinstance(cell, dict) and "f" in cell and bool(ledger_calls(str(cell["f"])))


def bind(cell: Any, previous: Any, chart: Chart) -> Any:
    """``cell`` with ``a`` for its literal codes: a code ``previous`` already bound keeps its
    account; a new code is bound to the account that has it now."""
    if not isinstance(cell, dict) or "f" not in cell:
        return cell
    before = previous.get("a") if isinstance(previous, dict) else None
    before = before if isinstance(before, dict) else {}
    refs: dict[str, str] = {}
    for code in literal_codes(str(cell["f"]))[:MAX_REFS]:
        kept = before.get(code)
        if isinstance(kept, str) and kept in chart.by_public_id:
            refs[code] = kept
            continue
        found = chart.code(code)
        if found is not None:
            refs[code] = found.public_id
    bound = {k: v for k, v in cell.items() if k != "a"}
    if refs:
        bound["a"] = refs
    return bound


def resolve(code: str, refs: Any, chart: Chart) -> ChartAccount | None:
    """The account of a single ``code``: through the cell's ``a`` first, else by current code."""
    if isinstance(refs, dict):
        public_id = refs.get(code)
        if isinstance(public_id, str):
            found = chart.by_public_id.get(public_id)
            if found is not None:
                return found
    return chart.code(code)


def rewrite_codes(formula: str, mapping: dict[str, str]) -> str:
    """``formula`` with the first-argument text literals of GL / GLBAL / TB calls that equal a key
    of ``mapping`` replaced by its value (other text untouched)."""
    if not mapping:
        return formula
    out: list[str] = []
    i, n = 0, len(formula)
    expect_code = False
    while i < n:
        ch = formula[i]
        if ch == '"':
            j, text = i + 1, []
            while j < n:
                if formula[j] == '"':
                    if j + 1 < n and formula[j + 1] == '"':
                        text.append('"')
                        j += 2
                        continue
                    break
                text.append(formula[j])
                j += 1
            literal = "".join(text)
            if expect_code and literal in mapping:
                out.append('"' + mapping[literal].replace('"', '""') + '"')
            else:
                out.append(formula[i : j + 1])
            expect_code = False
            i = j + 1
            continue
        if ch.isalpha() or ch == "_":
            j = i
            while j < n and (formula[j].isalnum() or formula[j] in "_."):
                j += 1
            name = formula[i:j].upper()
            k = j
            while k < n and formula[k] in " \t":
                k += 1
            if k < n and formula[k] == "(" and name in ACCOUNT_FUNCTIONS:
                out.append(formula[i : k + 1])
                i = k + 1
                while i < n and formula[i] in " \t":
                    out.append(formula[i])
                    i += 1
                expect_code = True
                continue
            out.append(formula[i:j])
            expect_code = False
            i = j
            continue
        out.append(ch)
        if ch not in " \t":
            expect_code = False
        i += 1
    return "".join(out)


def show(cell: Any, chart: Chart) -> Any:
    """``cell`` with its bound codes written as the accounts' current codes."""
    if not isinstance(cell, dict) or "f" not in cell or not isinstance(cell.get("a"), dict):
        return cell
    mapping: dict[str, str] = {}
    refs: dict[str, str] = {}
    for code, public_id in cell["a"].items():
        found = chart.by_public_id.get(public_id) if isinstance(public_id, str) else None
        if found is None:
            refs[code] = public_id
            continue
        if found.code != code.strip():
            mapping[code] = found.code
        refs[mapping.get(code, code)] = public_id
    if not mapping:
        return cell
    return {**cell, "f": rewrite_codes(str(cell["f"]), mapping), "a": refs}


def show_cells(cells: dict[str, Any], chart: Chart | None) -> dict[str, Any]:
    """Every bound formula of a tab with current codes (``chart`` loaded only when needed)."""
    if chart is None:
        return cells
    return {where: show(cell, chart) for where, cell in cells.items()}


def needs_chart(cells: dict[str, Any]) -> bool:
    return any(isinstance(cell, dict) and "a" in cell for cell in cells.values())
