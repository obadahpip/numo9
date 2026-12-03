"""The function registry (spec §7). L-02 registers the ledger functions (``server=True``)."""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .evaluator import Arg, scalar
from .values import (
    BLANK,
    DIV0,
    ERROR,
    NA,
    REF,
    VALUE,
    ErrorValue,
    RangeValue,
    compare,
    finite,
    round_half_away,
    text_to_number,
    to_bool,
    to_number,
)

Impl = Callable[[list[Arg]], Any]


@dataclass(frozen=True)
class FunctionSpec:
    name: str
    min_args: int
    max_args: int | None
    impl: Impl
    #: Evaluated by the server only (L-02 ledger functions); the browser shows the cached value.
    server: bool = False

    def call(self, args: list[Arg]) -> Any:
        if len(args) < self.min_args or (self.max_args is not None and len(args) > self.max_args):
            return ErrorValue(ERROR)
        return self.impl(args)


FUNCTIONS: dict[str, FunctionSpec] = {}


def register(spec: FunctionSpec) -> FunctionSpec:
    FUNCTIONS[spec.name] = spec
    return spec


# ---- helpers ---------------------------------------------------------------------------------


def _numbers(args: list[Arg]) -> list[float] | ErrorValue:
    """SUM-style numbers: references give their numbers (errors propagate), value arguments are
    converted (spec §7, SUM)."""
    found: list[float] = []
    for arg in args:
        value = arg.value()
        if arg.is_reference or isinstance(value, RangeValue):
            if isinstance(value, ErrorValue):
                return value
            cells = value.cells() if isinstance(value, RangeValue) else [value]
            for cell in cells:
                if isinstance(cell, ErrorValue):
                    return cell
                if type(cell) is float:
                    found.append(cell)
        else:
            number = to_number(value)
            if isinstance(number, ErrorValue):
                return number
            found.append(number)
    return found


def _fsum(numbers: list[float]) -> Any:
    total = 0.0
    for number in numbers:
        total = total + number
    return finite(total)


def _sum(args: list[Arg]) -> Any:
    numbers = _numbers(args)
    return numbers if isinstance(numbers, ErrorValue) else _fsum(numbers)


def _average(args: list[Arg]) -> Any:
    numbers = _numbers(args)
    if isinstance(numbers, ErrorValue):
        return numbers
    if not numbers:
        return ErrorValue(DIV0)
    total = _fsum(numbers)
    if isinstance(total, ErrorValue):
        return total
    return finite(total / len(numbers))


def _min_max(pick: Callable[[list[float]], float]) -> Impl:
    def impl(args: list[Arg]) -> Any:
        numbers = _numbers(args)
        if isinstance(numbers, ErrorValue):
            return numbers
        return pick(numbers) if numbers else 0.0

    return impl


def _count(args: list[Arg]) -> Any:
    count = 0
    for arg in args:
        value = arg.value()
        if arg.is_reference or isinstance(value, RangeValue):
            if isinstance(value, RangeValue):
                count += sum(1 for cell in value.cells() if type(cell) is float)
            elif type(value) is float:
                count += 1
        elif not isinstance(to_number(value), ErrorValue):
            count += 1
    return float(count)


def _counta(args: list[Arg]) -> Any:
    count = 0
    for arg in args:
        value = arg.value()
        if arg.is_reference or isinstance(value, RangeValue):
            cells = value.cells() if isinstance(value, RangeValue) else [value]
            count += sum(1 for cell in cells if cell is not BLANK)
        else:
            count += 1
    return float(count)


def _abs(args: list[Arg]) -> Any:
    number = to_number(args[0].scalar())
    return number if isinstance(number, ErrorValue) else abs(number)


def _round(args: list[Arg]) -> Any:
    number = to_number(args[0].scalar())
    if isinstance(number, ErrorValue):
        return number
    places = to_number(args[1].scalar())
    if isinstance(places, ErrorValue):
        return places
    return round_half_away(number, math.trunc(places))


def _if(args: list[Arg]) -> Any:
    test = to_bool(args[0].scalar())
    if isinstance(test, ErrorValue):
        return test
    if test:
        return args[1].value()
    return args[2].value() if len(args) > 2 else False


def _iferror(args: list[Arg]) -> Any:
    value = args[0].scalar()
    return args[1].value() if isinstance(value, ErrorValue) else value


def _logical(args: list[Arg]) -> list[bool] | ErrorValue:
    found: list[bool] = []
    for arg in args:
        value = arg.value()
        if arg.is_reference or isinstance(value, RangeValue):
            if isinstance(value, ErrorValue):
                return value
            cells = value.cells() if isinstance(value, RangeValue) else [value]
            for cell in cells:
                if isinstance(cell, ErrorValue):
                    return cell
                if isinstance(cell, bool):
                    found.append(cell)
                elif type(cell) is float:
                    found.append(cell != 0)
        else:
            flag = to_bool(value)
            if isinstance(flag, ErrorValue):
                return flag
            found.append(flag)
    return found if found else ErrorValue(VALUE)


def _and(args: list[Arg]) -> Any:
    flags = _logical(args)
    return flags if isinstance(flags, ErrorValue) else all(flags)


def _or(args: list[Arg]) -> Any:
    flags = _logical(args)
    return flags if isinstance(flags, ErrorValue) else any(flags)


def _not(args: list[Arg]) -> Any:
    flag = to_bool(args[0].scalar())
    return flag if isinstance(flag, ErrorValue) else not flag


# ---- SUMIF -----------------------------------------------------------------------------------

_CRITERION = re.compile(r"^(<=|>=|<>|<|>|=)?(.*)$", re.DOTALL)


def _criterion(value: Any) -> Callable[[Any], bool] | ErrorValue:
    """A cell matcher for SUMIF's criteria (spec §7)."""
    if isinstance(value, ErrorValue):
        return value
    if value is BLANK:
        value = ""
    if not isinstance(value, str):
        target = value

        def same(cell: Any) -> bool:
            return (
                type(cell) is type(target)
                and not isinstance(cell, ErrorValue)
                and compare(cell, target) == 0
            )

        return same
    match = _CRITERION.match(value)
    op, operand = (match.group(1) or "=", match.group(2)) if match else ("=", value)
    number = text_to_number(operand) if operand.strip(" ") else ErrorValue(VALUE)
    target_v: Any = operand if isinstance(number, ErrorValue) else number
    if operand == "":
        if op == "=":
            return lambda cell: cell is BLANK or cell == ""
        if op == "<>":
            return lambda cell: cell is not BLANK and cell != ""
        return lambda cell: False

    def matches(cell: Any) -> bool:
        if isinstance(cell, ErrorValue):
            return False
        if op in ("=", "<>"):
            same = (
                cell is not BLANK and type(cell) is type(target_v) and compare(cell, target_v) == 0
            )
            return same if op == "=" else not same
        if cell is BLANK or type(cell) is not type(target_v):
            return False
        order = compare(cell, target_v)
        return {"<": order < 0, ">": order > 0, "<=": order <= 0, ">=": order >= 0}[op]

    return matches


def _sumif(args: list[Arg]) -> Any:
    area = args[0].value()
    if isinstance(area, ErrorValue):
        return area
    if not isinstance(area, RangeValue):
        area = RangeValue([[area]])
    matcher = _criterion(args[1].scalar())
    if isinstance(matcher, ErrorValue):
        return matcher
    summed = area
    if len(args) > 2:
        summed = args[2].value()
        if isinstance(summed, ErrorValue):
            return summed
        if not isinstance(summed, RangeValue):
            summed = RangeValue([[summed]])
        if (summed.height, summed.width) != (area.height, area.width):
            return ErrorValue(VALUE)
    total = 0.0
    for cell, add in zip(area.cells(), summed.cells(), strict=True):
        if matcher(cell):
            if isinstance(add, ErrorValue):
                return add
            if type(add) is float:
                total = total + add
    return finite(total)


# ---- lookups ---------------------------------------------------------------------------------


def _same_type(a: Any, b: Any) -> bool:
    return type(a) is type(b) and a is not BLANK and not isinstance(a, ErrorValue)


def _vlookup(args: list[Arg]) -> Any:
    wanted = args[0].scalar()
    if isinstance(wanted, ErrorValue):
        return wanted
    if not args[1].is_reference:
        return ErrorValue(VALUE)
    table = args[1].value()
    if isinstance(table, ErrorValue):
        return table
    if not isinstance(table, RangeValue):
        table = RangeValue([[table]])
    col = to_number(args[2].scalar())
    if isinstance(col, ErrorValue):
        return col
    index = math.trunc(col)
    if index < 1:
        return ErrorValue(VALUE)
    if index > table.width:
        return ErrorValue(REF)
    approximate: Any = True
    if len(args) > 3 and not args[3].is_empty:
        approximate = to_bool(args[3].scalar())
        if isinstance(approximate, ErrorValue):
            return approximate
    if wanted is BLANK:
        return ErrorValue(NA)
    found: int | None = None
    for i, row in enumerate(table.rows):
        key = row[0]
        if not _same_type(key, wanted):
            continue
        order = compare(key, wanted)
        if not approximate:
            if order == 0:
                found = i
                break
        else:
            if order > 0:
                break
            found = i
    if found is None:
        return ErrorValue(NA)
    return table.rows[found][index - 1]


def _vector(value: Any) -> list[Any] | None:
    if not isinstance(value, RangeValue):
        return [value]
    if value.height == 1:
        return list(value.rows[0])
    if value.width == 1:
        return [row[0] for row in value.rows]
    return None


def _xlookup(args: list[Arg]) -> Any:
    wanted = args[0].scalar()
    if isinstance(wanted, ErrorValue):
        return wanted
    lookup_raw, result_raw = args[1].value(), args[2].value()
    if isinstance(lookup_raw, ErrorValue):
        return lookup_raw
    if isinstance(result_raw, ErrorValue):
        return result_raw
    keys, results = _vector(lookup_raw), _vector(result_raw)
    if keys is None or results is None or len(keys) != len(results):
        return ErrorValue(VALUE)
    modes = []
    for position, default in ((4, 0.0), (5, 1.0)):
        if len(args) > position and not args[position].is_empty:
            mode = to_number(args[position].scalar())
            if isinstance(mode, ErrorValue):
                return mode
            modes.append(math.trunc(mode))
        else:
            modes.append(int(default))
    match_mode, search_mode = modes
    if match_mode not in (0, -1, 1) or search_mode not in (1, -1):
        return ErrorValue(VALUE)
    order = range(len(keys)) if search_mode == 1 else range(len(keys) - 1, -1, -1)
    best: int | None = None
    for i in order:
        key = keys[i]
        if not _same_type(key, wanted):
            continue
        cmp = compare(key, wanted)
        if cmp == 0:
            best = i
            break
        # match_mode −1: the largest key below; 1: the smallest key above.
        nearer = best is None or compare(key, keys[best]) * match_mode < 0
        if match_mode and cmp * match_mode > 0 and nearer:
            best = i
    if best is None:
        if len(args) > 3 and not args[3].is_empty:
            return args[3].value()
        return ErrorValue(NA)
    return results[best]


for _spec in (
    FunctionSpec("SUM", 1, None, _sum),
    FunctionSpec("SUMIF", 2, 3, _sumif),
    FunctionSpec("AVERAGE", 1, None, _average),
    FunctionSpec("COUNT", 1, None, _count),
    FunctionSpec("COUNTA", 1, None, _counta),
    FunctionSpec("MIN", 1, None, _min_max(min)),
    FunctionSpec("MAX", 1, None, _min_max(max)),
    FunctionSpec("ABS", 1, 1, _abs),
    FunctionSpec("ROUND", 2, 2, _round),
    FunctionSpec("IF", 2, 3, _if),
    FunctionSpec("IFERROR", 2, 2, _iferror),
    FunctionSpec("AND", 1, None, _and),
    FunctionSpec("OR", 1, None, _or),
    FunctionSpec("NOT", 1, 1, _not),
    FunctionSpec("VLOOKUP", 3, 4, _vlookup),
    FunctionSpec("XLOOKUP", 3, 6, _xlookup),
):
    register(_spec)

__all__ = ["FUNCTIONS", "FunctionSpec", "register", "scalar"]
