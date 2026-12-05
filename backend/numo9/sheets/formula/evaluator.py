"""Evaluates an AST against cell values (spec §3, §5)."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from ..cells import MAX_COLS, MAX_ROWS
from .parser import (
    Binary,
    Bool,
    Call,
    Empty,
    Err,
    Node,
    Num,
    Percent,
    RangeRef,
    Ref,
    Str,
    Unary,
)
from .values import (
    BLANK,
    DIV0,
    NAME,
    NUM,
    REF,
    VALUE,
    ErrorValue,
    RangeValue,
    compare,
    finite,
    round15,
    to_number,
    to_text,
)

#: (canonical sheet name or None, row, col) → the cell's value.
CellReader = Callable[[str, int, int], Any]


class Context:
    """Where a formula runs: its own tab, the tab names and the cell values."""

    def __init__(
        self, sheet: str, sheet_names: dict[str, str], read: CellReader, cell: Any = None
    ) -> None:
        self.sheet = sheet
        self.sheet_names = sheet_names  # lower-case → canonical
        self.read = read
        #: The stored form of the cell being evaluated (ledger functions read its ``a``, L-02).
        self.cell = cell

    def resolve(self, name: str | None) -> str | None:
        if name is None:
            return self.sheet
        return self.sheet_names.get(name.lower())


class Arg:
    """A function argument: its node and its (lazily computed) value."""

    __slots__ = ("_ctx", "_done", "_value", "node")

    def __init__(self, node: Node, ctx: Context) -> None:
        self.node, self._ctx, self._done, self._value = node, ctx, False, None

    @property
    def is_reference(self) -> bool:
        return isinstance(self.node, Ref | RangeRef)

    @property
    def cell(self) -> Any:
        """The stored form of the formula's own cell."""
        return self._ctx.cell

    @property
    def is_empty(self) -> bool:
        return isinstance(self.node, Empty)

    def value(self) -> Any:
        """The raw value (a ``RangeValue`` for a range)."""
        if not self._done:
            self._value, self._done = evaluate(self.node, self._ctx), True
        return self._value

    def scalar(self) -> Any:
        return scalar(self.value())


def scalar(value: Any) -> Any:
    """A range where one value is needed: one cell → its value, more → ``#VALUE!`` (spec §3)."""
    if isinstance(value, RangeValue):
        if value.height == 1 and value.width == 1:
            return value.rows[0][0]
        return ErrorValue(VALUE)
    return value


def _cell(ctx: Context, node: Ref) -> Any:
    sheet = ctx.resolve(node.sheet)
    if sheet is None or not (1 <= node.row <= MAX_ROWS and 1 <= node.col <= MAX_COLS):
        return ErrorValue(REF)
    return ctx.read(sheet, node.row, node.col)


def _range(ctx: Context, node: RangeRef) -> Any:
    sheet = ctx.resolve(node.sheet)
    if sheet is None or not (
        node.row1 >= 1 and node.row2 <= MAX_ROWS and node.col1 >= 1 and node.col2 <= MAX_COLS
    ):
        return ErrorValue(REF)
    return RangeValue(
        [
            [ctx.read(sheet, row, col) for col in range(node.col1, node.col2 + 1)]
            for row in range(node.row1, node.row2 + 1)
        ]
    )


def _arith(op: str, a: float, b: float) -> Any:
    if op == "+":
        result = a + b
    elif op == "-":
        result = a - b
    elif op == "*":
        result = a * b
    elif op == "/":
        if b == 0:
            return ErrorValue(DIV0)
        result = a / b
    else:  # ^
        if a == 0 and b == 0:
            return ErrorValue(NUM)
        if a == 0 and b < 0:
            return ErrorValue(DIV0)
        if a < 0 and not float(b).is_integer():
            return ErrorValue(NUM)
        try:
            result = math.pow(a, b)
        except (OverflowError, ValueError):
            return ErrorValue(NUM)
    return finite(result)


def evaluate(node: Node, ctx: Context) -> Any:
    """The value of ``node``: a scalar or a ``RangeValue``."""
    if isinstance(node, Num):
        return finite(node.value)
    if isinstance(node, Str):
        return node.value
    if isinstance(node, Bool):
        return node.value
    if isinstance(node, Err):
        return ErrorValue(node.code)
    if isinstance(node, Empty):
        return BLANK
    if isinstance(node, Ref):
        return _cell(ctx, node)
    if isinstance(node, RangeRef):
        return _range(ctx, node)
    if isinstance(node, Unary):
        value = to_number(scalar(evaluate(node.operand, ctx)))
        if isinstance(value, ErrorValue):
            return value
        return -value if node.op == "-" else value
    if isinstance(node, Percent):
        value = to_number(scalar(evaluate(node.operand, ctx)))
        if isinstance(value, ErrorValue):
            return value
        return value / 100
    if isinstance(node, Binary):
        left = scalar(evaluate(node.left, ctx))
        right = scalar(evaluate(node.right, ctx))
        op = node.op
        if op == "&":
            text_a, text_b = to_text(left), to_text(right)
            if isinstance(text_a, ErrorValue):
                return text_a
            if isinstance(text_b, ErrorValue):
                return text_b
            return text_a + text_b
        if op in ("=", "<>", "<", ">", "<=", ">="):
            if isinstance(left, ErrorValue):
                return left
            if isinstance(right, ErrorValue):
                return right
            order = compare(left, right)
            return {
                "=": order == 0,
                "<>": order != 0,
                "<": order < 0,
                ">": order > 0,
                "<=": order <= 0,
                ">=": order >= 0,
            }[op]
        a, b = to_number(left), to_number(right)
        if isinstance(a, ErrorValue):
            return a
        if isinstance(b, ErrorValue):
            return b
        return _arith(op, a, b)
    if isinstance(node, Call):
        from .functions import FUNCTIONS

        spec = FUNCTIONS.get(node.name)
        if spec is None:
            return ErrorValue(NAME)
        return spec.call([Arg(arg, ctx) for arg in node.args])
    return ErrorValue(VALUE)


def final(value: Any) -> Any:
    """A formula's final value (spec §5): blank → 0, a one-cell range → its value, a number in
    its 15-digit form."""
    value = scalar(value)
    if value is BLANK:
        return 0.0
    if type(value) is float:
        return round15(value)
    return value
