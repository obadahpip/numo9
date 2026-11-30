"""FN-02-T02 — the reference loan fixtures (tests/fixtures/finance/loans/*.yaml) are complete and
internally consistent, their sources are recorded, and they are exactly what the two independent
reference calculators produce (so a hand edit or a calculator change cannot slip in unnoticed).

These tests never import the engine: they check the fixtures the engine is later tested against."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests import loan_reference_calculators as ref

LOANS = sorted(ref.FIXTURES.glob("*.yaml"))
EXPECTED_IDS = {
    "car_loan",
    "equipment_quarterly",
    "mortgage_semi_annual",
    "interest_free",
    "balloon",
    "interest_only",
    "fixed_principal",
    "semi_monthly",
    "loc_daily",
    "usd_loan",
    "rate_change",
    "early_repayment",
}


def load(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data


def money(value: str) -> Decimal:
    amount = Decimal(value)
    assert amount == amount.quantize(Decimal("0.01")), f"{value} is not in cents"
    return amount


def test_the_twelve_loans_are_there() -> None:
    assert {p.stem for p in LOANS} == EXPECTED_IDS
    assert {load(p)["id"] for p in LOANS} == EXPECTED_IDS


@pytest.mark.parametrize("path", LOANS, ids=lambda p: p.stem)
def test_sources_are_recorded_and_both_calculators_agree(path: Path) -> None:
    check = load(path)["verification"]
    assert "Fraction" in check["calculator_a"] and "numpy-financial" in check["calculator_b"]
    assert check["differences"] == 0
    assert check["lines_compared"] == len(load(path)["lines"])
    assert check["max_unrounded_interest_gap"] < 1e-6


@pytest.mark.parametrize("path", LOANS, ids=lambda p: p.stem)
def test_lines_are_internally_consistent(path: Path) -> None:
    data = load(path)
    terms, expected, lines = data["terms"], data["expected"], data["lines"]
    loc = terms["payment_type"] == "line_of_credit"
    cumulative = Decimal("0.00")
    previous_closing = money(terms["principal"])
    previous_date = ""
    for k, line in enumerate(lines, start=1):
        opening, payment = money(line["opening"]), money(line["payment"])
        interest, principal = money(line["interest"]), money(line["principal"])
        closing = money(line["closing"])
        assert line["n"] == k
        assert line["date"] > previous_date
        assert opening == previous_closing, f"line {k}: opening ≠ previous closing"
        assert closing == opening - principal, f"line {k}: closing ≠ opening − principal"
        if loc:
            draws, repayments = money(line["draws"]), money(line["repayments"])
            assert principal == repayments - draws
            assert payment == interest + repayments
        else:
            assert payment == interest + principal, f"line {k}: payment ≠ interest + principal"
            assert interest >= 0 and principal >= 0
            assert closing >= 0
        cumulative += interest
        assert money(line["cumulative_interest"]) == cumulative
        previous_closing, previous_date = closing, line["date"]
    assert len(lines) == expected["count"]
    assert sum(money(ln["interest"]) for ln in lines) == money(expected["total_interest"])
    assert sum(money(ln["payment"]) for ln in lines) == money(expected["total_paid"])
    assert money(lines[-1]["closing"]) == money(expected["closing_balance"])
    if not loc:
        principal_total = sum(money(ln["principal"]) for ln in lines)
        assert principal_total == money(terms["principal"]), "Σ principal ≠ loan"
        assert money(expected["closing_balance"]) == 0
        assert money(expected["total_paid"]) == money(terms["principal"]) + cumulative
        assert expected["payoff_date"] == lines[-1]["date"]
        assert money(expected["final_payment"]) == money(lines[-1]["payment"])


@pytest.mark.parametrize("path", LOANS, ids=lambda p: p.stem)
def test_regular_payments_are_level(path: Path) -> None:
    """Blended loans: every payment but the last equals the payment of its rate period (plus any
    extra), so the residual is only ever in the final line."""
    data = load(path)
    if data["terms"]["payment_type"] != "blended":
        pytest.skip("not a blended loan")
    regular = [money(p) for p in data["expected"]["payments"]]
    allowed = set(regular)
    for line in data["lines"][:-1]:
        assert money(line["payment"]) - money(line.get("extra", "0.00")) in allowed


def test_car_loan_anchor() -> None:
    data = load(ref.FIXTURES / "car_loan.yaml")
    payments = [money(ln["payment"]) for ln in data["lines"]]
    assert payments[:59] == [Decimal("692.88")] * 59
    assert payments[59] == Decimal("692.64")
    assert money(data["lines"][-1]["closing"]) == 0
    assert data["verification"]["half_cent_ties"] == [1]  # 35,000 × 0.005825 = 203.875 → 203.88


def test_interest_free_and_special_cases() -> None:
    zero = load(ref.FIXTURES / "interest_free.yaml")
    assert {ln["interest"] for ln in zero["lines"]} == {"0.00"}
    assert (
        zero["expected"]["payments"] == ["277.78"] and zero["expected"]["final_payment"] == "277.70"
    )
    balloon = load(ref.FIXTURES / "balloon.yaml")
    assert money(balloon["expected"]["final_payment"]) > money(balloon["terms"]["balloon"])
    early = load(ref.FIXTURES / "early_repayment.yaml")
    assert early["expected"]["count"] < early["terms"]["payments"]
    change = load(ref.FIXTURES / "rate_change.yaml")
    assert len(change["expected"]["payments"]) == 2


def test_fixtures_are_what_the_reference_calculators_produce() -> None:
    for spec in ref.SPECS:
        data, check = ref.fixture(spec)
        assert not check["differences"], (spec.id, check["differences"][:3])
        assert load(ref.FIXTURES / f"{spec.id}.yaml") == data, f"{spec.id}.yaml differs: regenerate"
    dates, problems = ref.date_fixture()
    assert not problems
    assert load(ref.FIXTURES.parent / "payment_dates.yaml") == dates


def test_payment_date_fixture_covers_the_card_edge_cases() -> None:
    cases = {c["name"]: c for c in load(ref.FIXTURES.parent / "payment_dates.yaml")["cases"]}
    assert cases["monthly_31_jan"]["nominal"][:3] == ["2027-01-31", "2027-02-28", "2027-03-31"]
    assert cases["monthly_31_jan_leap"]["nominal"][1] == "2028-02-29"
    assert cases["semi_monthly_from_15th"]["nominal"][:4] == [
        "2027-01-15",
        "2027-01-31",
        "2027-02-15",
        "2027-02-28",
    ]
    assert {c["frequency"] for c in cases.values()} == set(ref.PAYMENTS_PER_YEAR)
    assert cases["monthly_1st_rolled"]["paid"][1] == "2027-01-04"
