"""H-11-T03: the safe evaluator — fixtures evaluate exactly in Decimal, malicious expressions are
refused before anything runs, limits and the timeout hold; Hypothesis fuzzing on random ASTs:
every input either evaluates to a finite Decimal or raises a FormulaError — nothing else."""

from __future__ import annotations

import ast
from decimal import Decimal

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

import numo9.formulas
from numo9.formulas.evaluator import (
    MAX_LENGTH,
    FormulaError,
    evaluate,
    parse,
    variables,
)

D = Decimal


@pytest.mark.parametrize(
    ("expression", "inputs", "expected"),
    [
        ("sqrt(2*D*S/H)", {"D": 1200, "S": 50, "H": 2}, "244.9489742783178098197284074705891"),
        ("0.1 + 0.2", {}, "0.3"),
        ("z*sigma_d*sqrt(L)", {"z": "1.645", "sigma_d": "3", "L": 9}, "14.805"),
        ("d*L + SS", {"d": "3.2877", "L": 14, "SS": "14.805"}, "60.8328"),
        ("round(2.345, 2)", {}, "2.35"),
        ("round(2.5)", {}, "3"),
        ("ceil(2.01) + floor(-2.01)", {}, "0"),
        ("min(3, a, 7) + max(1, 2) + abs(-4)", {"a": 2}, "8"),
        ("2**10", {}, "1024"),
        ("4**0.5", {}, "2.000000000000000000000000000000000"),
        ("-a + +b", {"a": "1.5", "b": 2}, "0.5"),
        ("exp(ln(1))", {}, "1"),
        ("norm_ppf(0.95)", {}, "1.644853626951"),
        ("norm_ppf(0.5)", {}, "0E-12"),
        ("1/3", {}, "0.3333333333333333333333333333333333"),
        ("1_000 * 1e-3", {}, "1.000"),
    ],
)
def test_fixtures_evaluate_exactly(
    expression: str, inputs: dict[str, object], expected: str
) -> None:
    result = evaluate(expression, inputs)
    assert isinstance(result, Decimal)
    assert str(result) == expected


def test_package_entry_point_and_float_inputs_through_str() -> None:
    assert numo9.formulas.evaluate("a*3", {"a": 0.1}) == D("0.3")
    assert variables("sqrt(2*D*S/H) + D") == frozenset({"D", "S", "H"})
    assert parse("max(a, b)").functions == frozenset({"max"})


@pytest.mark.parametrize(
    ("expression", "code"),
    [
        ("__import__('os').system('ls')", "formulas.node"),
        ("__import__('os')", "formulas.function"),
        ("().__class__.__bases__[0].__subclasses__()", "formulas.node"),
        ("a.real", "formulas.node"),
        ("(lambda: 1)()", "formulas.node"),
        ("[x for x in range(10)]", "formulas.node"),
        ("{'a': 1}", "formulas.node"),
        ("a[0]", "formulas.node"),
        ("a if b else c", "formulas.node"),
        ("a < b", "formulas.node"),
        ("a and b", "formulas.node"),
        ("a % b", "formulas.node"),
        ("a // b", "formulas.node"),
        ("~a", "formulas.node"),
        ("'text'", "formulas.node"),
        ("True + 1", "formulas.node"),
        ("None", "formulas.node"),
        ("1j", "formulas.node"),
        ("eval('1')", "formulas.function"),
        ("open('/etc/passwd')", "formulas.function"),
        ("sqrt.__call__(4)", "formulas.node"),
        ("sqrt(x=4)", "formulas.node"),
        ("max(*a)", "formulas.node"),
        ("sqrt(1, 2)", "formulas.arguments"),
        ("round()", "formulas.arguments"),
        ("__builtins__", "formulas.name"),
        ("_a + 1", "formulas.name"),
        ("sqrt + 1", "formulas.name"),
        ("a = 1", "formulas.syntax"),
        ("import os", "formulas.syntax"),
        ("1 +", "formulas.syntax"),
        ("", "formulas.syntax"),
        ("f'{a}'", "formulas.node"),
        ("(yield)", "formulas.node"),
        ("(a := 1)", "formulas.node"),
    ],
)
def test_malicious_and_forbidden_expressions_are_refused(expression: str, code: str) -> None:
    with pytest.raises(FormulaError) as refused:
        evaluate(expression, {"a": 1, "b": 2, "c": 3})
    assert refused.value.code == code, refused.value.message


@pytest.mark.parametrize(
    ("expression", "inputs", "code"),
    [
        ("1/0", {}, "formulas.division_by_zero"),
        ("a/b", {"a": 1, "b": 0}, "formulas.division_by_zero"),
        ("sqrt(-1)", {}, "formulas.domain"),
        ("ln(0)", {}, "formulas.domain"),
        ("(-8)**(1/3)", {}, "formulas.domain"),
        ("norm_ppf(1)", {}, "formulas.domain"),
        ("norm_ppf(0)", {}, "formulas.domain"),
        ("1e9999999", {}, "formulas.overflow"),
        ("a*1", {"a": D("1e9999999")}, "formulas.overflow"),
        ("10**1001", {}, "formulas.exponent"),
        ("(10**1000)**1000", {}, "formulas.overflow"),
        ("exp(10000000)", {}, "formulas.overflow"),
        ("round(1.5, 0.5)", {}, "formulas.arguments"),
        ("round(1.5, 40)", {}, "formulas.arguments"),
        ("a*2", {}, "formulas.missing_input"),
        ("a*2", {"a": "x"}, "formulas.input"),
        ("a*2", {"a": True}, "formulas.input"),
        ("a*2", {"a": float("nan")}, "formulas.input"),
        ("a*2", {"a": D("Infinity")}, "formulas.input"),
        ("a*2", {"a": None}, "formulas.input"),
    ],
)
def test_runtime_refusals_have_codes(expression: str, inputs: dict[str, object], code: str) -> None:
    with pytest.raises(FormulaError) as refused:
        evaluate(expression, inputs)
    assert refused.value.code == code, refused.value.message


def test_size_depth_and_node_limits() -> None:
    with pytest.raises(FormulaError, match="at most") as refused:
        parse("1+" * (MAX_LENGTH // 2) + "1")
    assert refused.value.code == "formulas.too_long"
    with pytest.raises(FormulaError) as refused:
        parse("(" * 40 + "a" + ")" * 40 + "+" + "-" * 40 + "a")
    assert refused.value.code == "formulas.too_complex"
    with pytest.raises(FormulaError) as refused:
        parse("+".join(["a"] * 120))
    assert refused.value.code == "formulas.too_complex"
    with pytest.raises(FormulaError) as refused:
        parse("max(" + ",".join(["1"] * 17) + ")")
    assert refused.value.code == "formulas.arguments"


def test_timeout_is_enforced() -> None:
    with pytest.raises(FormulaError) as refused:
        evaluate("a*a + a*a + a*a", {"a": 2}, timeout=-1)
    assert refused.value.code == "formulas.timeout"


# ---- fuzzing ---------------------------------------------------------------------------------

_LEAVES = st.one_of(
    st.integers(-(10**6), 10**6).map(str),
    st.decimals(allow_nan=False, allow_infinity=False, places=4, min_value=-1e6, max_value=1e6).map(
        str
    ),
    st.sampled_from(["a", "b", "c", "zz", "_x", "__class__", "True", "None", "'s'", "1e400"]),
)
_BINARY = st.sampled_from(["+", "-", "*", "/", "**", "%", "//", "<", "and", "|", "@"])
_FUNCS = st.sampled_from([*numo9.formulas.evaluator.FUNCTIONS, "eval", "getattr", "type", "len"])


def _expressions() -> st.SearchStrategy[str]:
    return st.recursive(
        _LEAVES,
        lambda inner: st.one_of(
            st.tuples(inner, _BINARY, inner).map(lambda t: f"({t[0]} {t[1]} {t[2]})"),
            st.tuples(st.sampled_from(["-", "+", "~", "not "]), inner).map(
                lambda t: f"{t[0]}{t[1]}"
            ),
            st.tuples(_FUNCS, st.lists(inner, max_size=3)).map(
                lambda t: f"{t[0]}({', '.join(t[1])})"
            ),
            inner.map(lambda e: f"{e}.real"),
            inner.map(lambda e: f"{e}[0]"),
            inner.map(lambda e: f"(lambda: {e})()"),
            st.tuples(inner, inner, inner).map(lambda t: f"({t[0]} if {t[1]} else {t[2]})"),
        ),
        max_leaves=12,
    )


INPUTS = {"a": D("2.5"), "b": D(-3), "c": D(0), "zz": D("1e6")}


@settings(max_examples=400, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(_expressions())
def test_fuzz_random_expressions_never_escape(expression: str) -> None:
    try:
        result = evaluate(expression, INPUTS)
    except FormulaError as error:
        assert error.code.startswith("formulas.")
    else:
        assert isinstance(result, Decimal) and result.is_finite()


def _random_ast() -> st.SearchStrategy[ast.expr]:
    leaf = st.one_of(
        st.integers(-1000, 1000).map(lambda v: ast.Constant(v)),
        st.sampled_from(["a", "b", "c"]).map(lambda n: ast.Name(n, ast.Load())),
    )
    ops = st.sampled_from([ast.Add(), ast.Sub(), ast.Mult(), ast.Div(), ast.Pow()])
    return st.recursive(
        leaf,
        lambda inner: st.one_of(
            st.builds(ast.BinOp, inner, ops, inner),
            st.builds(ast.UnaryOp, st.sampled_from([ast.USub(), ast.UAdd()]), inner),
            st.tuples(st.sampled_from(["sqrt", "abs", "ceil", "floor", "ln", "exp"]), inner).map(
                lambda t: ast.Call(ast.Name(t[0], ast.Load()), [t[1]], [])
            ),
            st.tuples(st.sampled_from(["min", "max"]), st.lists(inner, min_size=1, max_size=4)).map(
                lambda t: ast.Call(ast.Name(t[0], ast.Load()), t[1], [])
            ),
        ),
        max_leaves=15,
    )


@settings(max_examples=400, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(_random_ast())
def test_fuzz_well_formed_asts_evaluate_or_refuse(tree: ast.expr) -> None:
    source = ast.unparse(ast.fix_missing_locations(ast.Expression(tree)))
    if len(source) > MAX_LENGTH:
        return
    try:
        result = evaluate(source, INPUTS)
    except FormulaError as error:
        assert error.code in {
            "formulas.division_by_zero",
            "formulas.domain",
            "formulas.overflow",
            "formulas.exponent",
            "formulas.too_complex",
            "formulas.timeout",
        }, (source, error.code)
    else:
        assert result.is_finite()
