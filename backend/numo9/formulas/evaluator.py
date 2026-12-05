"""The safe formula evaluator (H-11-T03, ADR-0014 §1–2): ``evaluate(expression, inputs)``.

A formula is **one arithmetic expression** in Python syntax — ``sqrt(2*D*S/H)`` — parsed with
``ast.parse(mode="eval")`` and checked against an **allow-list** before anything runs:

- numbers (integer / decimal literals, read from their source text so ``0.1`` is exactly 0.1),
  input names, ``+ - * / **``, unary ``-`` / ``+``, parentheses;
- calls of the functions in ``FUNCTIONS`` only (a bare name, positional arguments):
  ``sqrt ln exp min max abs round ceil floor norm_ppf``.

Everything else — attribute access, subscripts, comparisons, ``and``/``or``, conditional
expressions, lambdas, comprehensions, strings, keyword arguments, names starting with ``_`` — is
refused with a ``FormulaError`` whose ``code`` is stable (``formulas.syntax``, ``formulas.node``,
``formulas.function``, ``formulas.name``, ``formulas.arguments``, ``formulas.too_long``,
``formulas.too_complex``).

Evaluation is **Decimal** arithmetic in a local context (``CONTEXT``: 34 digits, exponent range
±999,999, traps on invalid operations, division by zero and overflow). Every intermediate value
must be finite. Limits: ``MAX_LENGTH`` characters, ``MAX_NODES`` nodes, ``MAX_DEPTH`` depth,
``MAX_EXPONENT`` for ``**``, ``MAX_ARGS`` arguments, and a wall-clock budget (``timeout``, 100 ms
by default) checked at every node (``formulas.timeout``). Runtime refusals:
``formulas.division_by_zero``, ``formulas.domain`` (√ of a negative, ln 0, NaN, infinity),
``formulas.overflow``, ``formulas.exponent``, ``formulas.missing_input``, ``formulas.input``.

``norm_ppf(p)`` (the inverse standard normal: the *z* of a service level) is the one float
computation (``statistics.NormalDist``), rounded to 12 decimals. ``round(x[, places])`` rounds half
up; ``ceil`` / ``floor`` to integers.

The module is pure (no database; messages through gettext): ``parse`` / ``variables`` for
validation, ``evaluate`` for figures.
"""

from __future__ import annotations

import ast
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import (
    ROUND_CEILING,
    ROUND_FLOOR,
    ROUND_HALF_EVEN,
    ROUND_HALF_UP,
    Context,
    Decimal,
    DivisionByZero,
    InvalidOperation,
    Overflow,
    localcontext,
)
from statistics import NormalDist
from typing import Any

from django.utils.translation import gettext as _

MAX_LENGTH = 1_000
MAX_NODES = 200
MAX_DEPTH = 32
MAX_EXPONENT = Decimal(1_000)
MAX_ARGS = 16
MAX_ROUND_PLACES = 18
#: Seconds a single evaluation may take.
TIMEOUT = 0.1
PPF_PLACES = Decimal("1e-12")

CONTEXT = Context(
    prec=34,
    rounding=ROUND_HALF_EVEN,
    Emax=999_999,
    Emin=-999_999,
    traps=[InvalidOperation, DivisionByZero, Overflow],
)


class FormulaError(ValueError):
    """A refused formula or evaluation: ``code`` is stable (``formulas.…``), ``message`` is for
    people (translated with gettext), ``params`` fill it."""

    def __init__(self, code: str, message: str, **params: Any) -> None:
        self.code = code
        self.params = params
        self.message = message % params if params else message
        super().__init__(self.message)


# ---- the allow-list ------------------------------------------------------------------------

_OPERATORS: dict[type[ast.operator], Callable[[Decimal, Decimal], Decimal]] = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.Pow: lambda a, b: _power(a, b),
}
_UNARY: dict[type[ast.unaryop], Callable[[Decimal], Decimal]] = {
    ast.USub: lambda a: -a,
    ast.UAdd: lambda a: +a,
}
_ALLOWED_NODES: tuple[type[ast.AST], ...] = (
    ast.Expression,
    ast.BinOp,
    ast.UnaryOp,
    ast.Constant,
    ast.Name,
    ast.Call,
    ast.Load,
    *_OPERATORS,
    *_UNARY,
)


def _power(base: Decimal, exponent: Decimal) -> Decimal:
    if abs(exponent) > MAX_EXPONENT:
        raise FormulaError(
            "formulas.exponent",
            _("An exponent can be at most %(max)s in absolute value."),
            max=str(MAX_EXPONENT),
        )
    if exponent == exponent.to_integral_value():
        return base ** int(exponent)
    return base**exponent


def _round(value: Decimal, places: Decimal | None = None) -> Decimal:
    digits = Decimal(0) if places is None else places
    if digits != digits.to_integral_value() or abs(digits) > MAX_ROUND_PLACES:
        raise FormulaError(
            "formulas.arguments",
            _("round() takes a whole number of places between -%(max)s and %(max)s."),
            max=MAX_ROUND_PLACES,
        )
    return value.quantize(Decimal(1).scaleb(-int(digits)), rounding=ROUND_HALF_UP)


def _norm_ppf(p: Decimal) -> Decimal:
    if not Decimal(0) < p < Decimal(1):
        raise FormulaError(
            "formulas.domain",
            _("norm_ppf(p) needs 0 < p < 1 (a service level of 95 percent is 0.95)."),
        )
    return Decimal(repr(NormalDist().inv_cdf(float(p)))).quantize(PPF_PLACES)


@dataclass(frozen=True)
class Function:
    run: Callable[..., Decimal]
    min_args: int
    max_args: int


FUNCTIONS: dict[str, Function] = {
    "sqrt": Function(lambda x: x.sqrt(), 1, 1),
    "ln": Function(lambda x: x.ln(), 1, 1),
    "exp": Function(lambda x: x.exp(), 1, 1),
    "min": Function(lambda *xs: min(xs), 1, MAX_ARGS),
    "max": Function(lambda *xs: max(xs), 1, MAX_ARGS),
    "abs": Function(lambda x: abs(x), 1, 1),
    "round": Function(_round, 1, 2),
    "ceil": Function(lambda x: x.to_integral_value(rounding=ROUND_CEILING), 1, 1),
    "floor": Function(lambda x: x.to_integral_value(rounding=ROUND_FLOOR), 1, 1),
    "norm_ppf": Function(_norm_ppf, 1, 1),
}


# ---- parsing -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Parsed:
    """A checked expression: its tree, the input names it reads and the functions it calls."""

    expression: str
    tree: ast.Expression
    names: frozenset[str]
    functions: frozenset[str]


def _node_name(node: ast.AST) -> str:
    return type(node).__name__


def _depth(tree: ast.AST) -> int:
    """The tree's depth, iteratively (a deep tree must not exhaust the Python stack)."""
    deepest, stack = 0, [(tree, 1)]
    while stack:
        node, level = stack.pop()
        deepest = max(deepest, level)
        if deepest > MAX_DEPTH:
            return deepest
        stack.extend((child, level + 1) for child in ast.iter_child_nodes(node))
    return deepest


def parse(expression: str) -> Parsed:
    """Parse and check ``expression`` against the allow-list (module docstring)."""
    if not isinstance(expression, str) or not expression.strip():
        raise FormulaError("formulas.syntax", _("Enter a formula, e.g. sqrt(2*D*S/H)."))
    if len(expression) > MAX_LENGTH:
        raise FormulaError(
            "formulas.too_long", _("A formula can be at most %(max)s characters."), max=MAX_LENGTH
        )
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
        raise FormulaError(
            "formulas.syntax",
            _("The formula isn't valid: %(detail)s."),
            detail=getattr(error, "msg", None) or "check brackets and operators",
        ) from None
    nodes = list(ast.walk(tree))
    if len(nodes) > MAX_NODES or _depth(tree) > MAX_DEPTH:
        raise FormulaError(
            "formulas.too_complex",
            _("The formula is too complex (at most %(nodes)s parts nested %(depth)s deep)."),
            nodes=MAX_NODES,
            depth=MAX_DEPTH,
        )
    names: set[str] = set()
    functions: set[str] = set()
    callees: set[int] = set()
    for node in nodes:  # first every construct, so the message names the forbidden one
        if not isinstance(node, _ALLOWED_NODES):
            raise FormulaError(
                "formulas.node",
                _(
                    "%(construct)s isn't allowed in a formula: use numbers, inputs, + - * / ** "
                    "and the listed functions."
                ),
                construct=_node_name(node),
            )
    for node in nodes:
        if isinstance(node, ast.Constant):
            if type(node.value) not in (int, float):
                raise FormulaError(
                    "formulas.node", _("Only numbers can be written in a formula, not %(value)r."),
                    value=node.value,
                )  # fmt: skip
        elif isinstance(node, ast.Call):
            func = node.func
            if not isinstance(func, ast.Name) or func.id not in FUNCTIONS:
                raise FormulaError(
                    "formulas.function",
                    _("%(name)s isn't a formula function: use %(allowed)s."),
                    name=func.id if isinstance(func, ast.Name) else _node_name(func),
                    allowed=", ".join(FUNCTIONS),
                )
            spec = FUNCTIONS[func.id]
            if node.keywords or any(isinstance(arg, ast.Starred) for arg in node.args):
                raise FormulaError(
                    "formulas.arguments", _("%(name)s() takes plain arguments only."), name=func.id
                )
            if not spec.min_args <= len(node.args) <= spec.max_args:
                raise FormulaError(
                    "formulas.arguments",
                    _("%(name)s() takes %(min)s to %(max)s arguments."),
                    name=func.id,
                    min=spec.min_args,
                    max=spec.max_args,
                )
            functions.add(func.id)
            callees.add(id(func))
    for node in nodes:
        if isinstance(node, ast.Name) and id(node) not in callees:
            if node.id.startswith("_") or node.id in FUNCTIONS:
                raise FormulaError(
                    "formulas.name", _("%(name)s can't be used as an input name."), name=node.id
                )
            names.add(node.id)
    assert isinstance(tree, ast.Expression)  # noqa: S101 — mode="eval"
    return Parsed(expression, tree, frozenset(names), frozenset(functions))


def variables(expression: str) -> frozenset[str]:
    """The input names ``expression`` reads (after the allow-list check)."""
    return parse(expression).names


# ---- evaluation ----------------------------------------------------------------------------


def to_decimal(name: str, value: Any) -> Decimal:
    """An input value as a finite Decimal (floats through ``str``; booleans refused)."""
    if isinstance(value, bool) or value is None:
        number = None
    elif isinstance(value, Decimal):
        number = value
    elif isinstance(value, int):
        number = Decimal(value)
    elif isinstance(value, float | str):
        try:
            number = Decimal(str(value).strip())
        except InvalidOperation:
            number = None
    else:
        number = None
    if number is None or not number.is_finite():
        raise FormulaError(
            "formulas.input",
            _("%(name)s must be a number (got %(value)r)."),
            name=name,
            value=value,
        )
    return number


class _Evaluator:
    def __init__(self, parsed: Parsed, values: Mapping[str, Decimal], timeout: float) -> None:
        self.parsed = parsed
        self.values = values
        self.deadline = time.monotonic() + timeout

    def run(self, node: ast.AST) -> Decimal:
        if time.monotonic() > self.deadline:
            raise FormulaError("formulas.timeout", _("The formula took too long to calculate."))
        result = self._value(node)
        if not result.is_finite():
            raise FormulaError(
                "formulas.domain", _("The formula gives no number for these inputs (not finite).")
            )
        return result

    def _value(self, node: ast.AST) -> Decimal:
        if isinstance(node, ast.Expression):
            return self.run(node.body)
        if isinstance(node, ast.Constant):
            text = ast.get_source_segment(self.parsed.expression.strip(), node)
            return +to_decimal("number", text if text is not None else node.value)
        if isinstance(node, ast.Name):
            if node.id not in self.values:
                raise FormulaError(
                    "formulas.missing_input", _("Enter a value for %(name)s."), name=node.id
                )
            return self.values[node.id]
        if isinstance(node, ast.BinOp):
            return _OPERATORS[type(node.op)](self.run(node.left), self.run(node.right))
        if isinstance(node, ast.UnaryOp):
            return _UNARY[type(node.op)](self.run(node.operand))
        if isinstance(node, ast.Call):
            assert isinstance(node.func, ast.Name)  # noqa: S101 — checked by parse
            args = [self.run(arg) for arg in node.args]
            return FUNCTIONS[node.func.id].run(*args)
        raise FormulaError("formulas.node", _("%(construct)s isn't allowed."), construct=node)


def evaluate(
    expression: str | Parsed, inputs: Mapping[str, Any], *, timeout: float = TIMEOUT
) -> Decimal:
    """The value of ``expression`` for ``inputs`` ({name: number}), as a finite Decimal."""
    parsed = expression if isinstance(expression, Parsed) else parse(expression)
    values = {
        name: to_decimal(name, value) for name, value in inputs.items() if name in parsed.names
    }
    with localcontext(CONTEXT):
        try:
            values = {name: +value for name, value in values.items()}  # to 34 digits, in range
            return _Evaluator(parsed, values, timeout).run(parsed.tree)
        except FormulaError:
            raise
        except DivisionByZero:
            raise FormulaError(
                "formulas.division_by_zero", _("The formula divides by zero.")
            ) from None
        except Overflow:
            raise FormulaError("formulas.overflow", _("The result is too large.")) from None
        except (InvalidOperation, ArithmeticError, ValueError):
            raise FormulaError(
                "formulas.domain",
                _(
                    "The formula gives no number for these inputs (e.g. the square root of a "
                    "negative number)."
                ),
            ) from None


__all__ = ["FUNCTIONS", "FormulaError", "Parsed", "evaluate", "parse", "variables"]
