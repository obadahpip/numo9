"""Workbook recalculation (spec §5, §6): the static dependency graph of the formula cells, cells
on a cycle, evaluation in topological order."""

from __future__ import annotations

import bisect
from collections import deque
from collections.abc import Mapping
from typing import Any

from ..cells import parse_address
from .evaluator import Context, evaluate, final
from .parser import Node, ParseError, RangeRef, Ref, parse, references
from .values import BLANK, CIRC, ERROR, ErrorValue, from_json

Key = tuple[str, str]  # (tab name, address)


def _literal(cell: Any) -> Any:
    if isinstance(cell, dict):
        return from_json(cell["v"]) if "v" in cell and "f" not in cell else BLANK
    return from_json(cell)


class _Formulas:
    """The formula cells of one tab, findable by row for range lookups."""

    def __init__(self) -> None:
        self.by_row: dict[int, list[tuple[int, Key]]] = {}
        self.rows: list[int] = []

    def add(self, row: int, col: int, key: Key) -> None:
        if row not in self.by_row:
            self.by_row[row] = []
            bisect.insort(self.rows, row)
        self.by_row[row].append((col, key))

    def within(self, row1: int, col1: int, row2: int, col2: int) -> list[Key]:
        found: list[Key] = []
        start = bisect.bisect_left(self.rows, row1)
        end = bisect.bisect_right(self.rows, row2)
        for row in self.rows[start:end]:
            found.extend(key for col, key in self.by_row[row] if col1 <= col <= col2)
        return found


_PARSED: dict[str, Node | ParseError] = {}


def parsed(formula: str) -> Node | ParseError:
    """The AST of a formula text (cached: stored references are absolute)."""
    node = _PARSED.get(formula)
    if node is None:
        try:
            node = parse(formula)
        except ParseError as error:
            node = error
        if len(_PARSED) > 50_000:
            _PARSED.clear()
        _PARSED[formula] = node
    return node


class Recalculation:
    """One recalculation of a workbook: ``sheets`` maps tab names (in tab order) to their cells."""

    def __init__(self, sheets: Mapping[str, Mapping[str, Any]]) -> None:
        self.sheets = sheets
        self.order = {name: i for i, name in enumerate(sheets)}
        self.names = {name.lower(): name for name in sheets}
        self.values: dict[Key, Any] = {}
        self.nodes: dict[Key, Node | ParseError] = {}
        self.position: dict[Key, tuple[int, int]] = {}
        self.index: dict[str, _Formulas] = {name: _Formulas() for name in sheets}
        for name, cells in sheets.items():
            for where, cell in cells.items():
                if isinstance(cell, dict) and "f" in cell:
                    spot = parse_address(where)
                    if spot is None:
                        continue
                    key = (name, where)
                    self.nodes[key] = parsed(str(cell["f"]))
                    self.position[key] = spot
                    self.index[name].add(spot[0], spot[1], key)
        self.deps = {key: self._dependencies(key) for key in self.nodes}

    def _dependencies(self, key: Key) -> list[Key]:
        node = self.nodes[key]
        if isinstance(node, ParseError):
            return []
        found: dict[Key, None] = {}
        for ref in references(node):
            sheet = key[0] if ref.sheet is None else self.names.get(ref.sheet.lower())
            if sheet is None:
                continue
            if isinstance(ref, Ref):
                rect = (ref.row, ref.col, ref.row, ref.col)
            else:
                assert isinstance(ref, RangeRef)  # noqa: S101 — references() yields only these
                rect = (ref.row1, ref.col1, ref.row2, ref.col2)
            for target in self.index[sheet].within(*rect):
                found[target] = None
        return list(found)

    def sort_key(self, key: Key) -> tuple[int, int, int]:
        row, col = self.position[key]
        return (self.order[key[0]], row, col)

    def read(self, sheet: str, row: int, col: int) -> Any:
        from ..cells import address

        where = address(row, col)
        key = (sheet, where)
        if key in self.values:
            return self.values[key]
        cell = self.sheets[sheet].get(where)
        if cell is None:
            return BLANK
        return _literal(cell)

    def evaluate(self, key: Key) -> Any:
        node = self.nodes[key]
        if isinstance(node, ParseError):
            return ErrorValue(ERROR)
        return final(evaluate(node, Context(key[0], self.names, self.read)))

    def cycles(self) -> dict[Key, ErrorValue]:
        """The cells left on cycles (L-01-T05 names their paths)."""
        return {}

    def run(self) -> dict[Key, Any]:
        self.values.update(self.cycles())
        pending = {key: 0 for key in self.nodes if key not in self.values}
        users: dict[Key, list[Key]] = {}
        for key in pending:
            for dep in self.deps[key]:
                if dep in pending:
                    pending[key] += 1
                    users.setdefault(dep, []).append(key)
        ready = deque(sorted((k for k, n in pending.items() if n == 0), key=self.sort_key))
        while ready:
            key = ready.popleft()
            self.values[key] = self.evaluate(key)
            for user in users.get(key, ()):
                pending[user] -= 1
                if pending[user] == 0:
                    ready.append(user)
        for key in pending:
            if key not in self.values:  # on a cycle not named by cycles()
                self.values[key] = ErrorValue(CIRC)
        return {key: self.values[key] for key in self.nodes}


def recalculate(sheets: Mapping[str, Mapping[str, Any]]) -> dict[Key, Any]:
    """Every formula cell's final value: ``{(tab, address): value}``."""
    return Recalculation(sheets).run()
