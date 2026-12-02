"""I-03-T23 — CCA compliance fixtures: tests/fixtures/compliance/cca/*.yaml (Class 8 half-year,
short year, recapture, terminal loss, AII, full-claim loss).

Each fixture holds its inputs (assets added / disposed of by class, net income for tax before CCA,
the tax year) and the hand-worked expected pools — opening UCC, additions, dispositions, half-year
/ AII adjustment, maximum CCA, claim, closing UCC, recapture, terminal loss — with the expected
effect on net income for tax. Rules of the worked answers (Income Tax Regulations Part XI; CRA
T4012 and the Schedule 8 guide): disposition = lesser of proceeds and capital cost; half-year rule
= ½ of net additions out of the base; AII (available for use 2019–2023) = 1.5 × net additions;
max CCA = rate × (UCC before CCA + adjustment), × days / 365 in a short year; negative UCC at the
year end = recapture (income, closing 0); empty class with UCC left = terminal loss (deduction,
closing 0); closing UCC = UCC before CCA − claim.

**Built now (must pass):** the pools are stored as the fixture states them and the I-03 services
run on them — impact (I-03-T12), optimal claim (T13), posting to the tax book with the accounting
book unchanged (T14), the loss carry-forward (T15), roll-forward of the closing UCC to the next
year (T06), the short-year day fraction (T02), the Schedule 8 feed (T22).

**Computed later (skipped, not faked):** the pools themselves come from I-03-T05 (additions /
dispositions from the register and I-05 disposals), T07 (half-year rule), T08 (AII factor as
effective-dated data), T09 (max CCA incl. short-year pro-ration), T10 (recapture / terminal loss)
and T16 (closing UCC when the claim is below the maximum). Those checks are written against the
fixtures and skipped with that reason until the services exist.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.assets.cca_claims import impact, optimal, roll_forward
from numo9.assets.cca_feed import schedule8_feed
from numo9.assets.cca_posting import CCARefused, ensure_claim_set, post_claims
from numo9.assets.models import LossCarryForward
from numo9.assets.tax_year import TaxYear
from numo9.ledger.balances import balances
from numo9.ledger.models import Book
from numo9.ledger.period_close import net_income
from numo9.tenancy.context import org_context

from .asset_helpers import org_with_chart
from .cca_helpers import journal, pool

pytestmark = [pytest.mark.django_db, pytest.mark.compliance]

FIXTURES = Path(__file__).parent / "fixtures" / "compliance" / "cca"
CASES: list[dict[str, Any]] = [
    yaml.safe_load(path.read_text(encoding="utf-8")) for path in sorted(FIXTURES.glob("*.yaml"))
]
IDS = [case["name"] for case in CASES]
D = Decimal
AMOUNTS = (
    "opening_ucc",
    "additions",
    "dispositions",
    "adjustments",
    "max_cca",
    "claim",
    "closing_ucc",
    "recapture",
    "terminal_loss",
)
COMPUTED_LATER = (
    "Pool computation is not built yet: I-03-T05 (additions/dispositions from the register and "
    "I-05 disposals), I-03-T07 (half-year rule), I-03-T08 (AII factor), I-03-T09 (max CCA incl. "
    "short-year pro-ration), I-03-T10 (recapture / terminal loss) and I-03-T16 (closing UCC when "
    "claim < max) come after I-05; this check compares their output with the fixture's worked "
    "pools once they exist."
)


def test_the_fixture_set_is_complete() -> None:
    assert set(IDS) == {
        "aii",
        "class8_half_year",
        "full_claim_loss",
        "recapture",
        "short_year",
        "terminal_loss",
    }
    for case in CASES:
        for row in case["pools"]:
            assert set(AMOUNTS) <= set(row), case["name"]
            # The worked pools are internally consistent: closing = UCC before CCA − claim, or 0
            # with recapture / terminal loss taking the remainder.
            before = D(row["opening_ucc"]) + D(row["additions"]) - D(row["dispositions"])
            closing = D(row["closing_ucc"])
            if D(row["recapture"]):
                assert closing == 0 and D(row["recapture"]) == -before, case["name"]
            elif D(row["terminal_loss"]):
                assert closing == 0 and D(row["terminal_loss"]) == before, case["name"]
            else:
                assert closing == before - D(row["claim"]), case["name"]
            assert D("0") <= D(row["claim"]) <= D(row["max_cca"]), case["name"]


def books(case: dict[str, Any]) -> Any:
    """An organisation with the case's net income for tax before CCA and its pools."""
    org = org_with_chart(f"CCA {case['name']}")
    year = case["tax_year"]
    if case.get("first_day"):
        ensure_claim_set(org, year, dt.date.fromisoformat(case["first_day"]))
    ni = D(case["ni_before_cca"])
    day = dt.date(year, case["fye"][0], case["fye"][1])
    if ni > 0:
        journal(org, [("1010", str(ni), "0"), ("4000", "0", str(ni))], date=day)
    elif ni < 0:
        journal(org, [("6080", str(-ni), "0"), ("1010", "0", str(-ni))], date=day)
    for row in case["pools"]:
        values = {k: row[k] for k in AMOUNTS}
        if "opening_source" in row:
            values["opening_source"] = row["opening_source"]
        pool(org, year, row["class_no"], **values)
    return org


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_impact_and_optimal(case: dict[str, Any]) -> None:
    org = books(case)
    expected = case["expected"]
    result = impact(org, case["tax_year"])
    assert result.ni_before_cca == D(case["ni_before_cca"])
    assert result.claim == D(expected["claim_total"])
    assert result.ni_after_cca == D(expected["ni_after_cca"])
    assert result.carry_forward == D(expected["carry_forward"])
    assert result.loss_effect == expected["loss_effect"]
    if "loss_created" in expected:
        assert result.loss_created == D(expected["loss_created"])
    if "optimal" in expected:
        assert optimal(org, case["tax_year"]) == {k: D(v) for k, v in expected["optimal"].items()}
    alternative = case.get("optimal_claim")
    if alternative:
        chosen = {k: D(v) for k, v in alternative["claims"].items()}
        other = impact(org, case["tax_year"], chosen)
        assert other.ni_after_cca == D(alternative["ni_after_cca"])
        assert other.carry_forward == D(alternative["carry_forward"])


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_posting_carry_forward_and_roll_forward(case: dict[str, Any]) -> None:
    org = books(case)
    year, expected = case["tax_year"], case["expected"]
    claims = ensure_claim_set(org, year)
    start, end = claims.year_start, claims.year_end
    with org_context(org):
        accounting_before = balances(Book.ACCOUNTING, organisation=org)
    if expected.get("posts", True):
        posted = post_claims(org, year)
        assert posted.claim_total == D(expected["claim_total"])
        with org_context(org):
            assert balances(Book.ACCOUNTING, organisation=org) == accounting_before
            assert net_income(org, Book.TAX, start, end) == D(expected["ni_after_cca"])
            carried = LossCarryForward.objects.filter(tax_year=year).first()
        stored = carried.amount_created if carried else D("0")
        assert stored == D(expected["carry_forward"])
    else:
        with pytest.raises(CCARefused) as refused:
            post_claims(org, year)
        assert refused.value.code == "tax.cca.nothing_to_post"
    opened = {p.class_no: p.opening_ucc for p in roll_forward(org, year + 1)}
    assert opened == {k: D(v) for k, v in expected["next_year_opening"].items()}


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_schedule8_feed(case: dict[str, Any]) -> None:
    org = books(case)
    feed = schedule8_feed(org, case["tax_year"])
    expected = case["expected"]
    assert [line.class_no for line in feed.lines] == [row["class_no"] for row in case["pools"]]
    assert feed.claim_total == D(expected["claim_total"])
    assert feed.recapture_total == D(expected.get("recapture_total", "0"))
    assert feed.terminal_loss_total == D(expected.get("terminal_loss_total", "0"))
    assert feed.closing_ucc_total == sum((D(r["closing_ucc"]) for r in case["pools"]), D("0"))


def test_short_year_day_fraction() -> None:
    (case,) = [c for c in CASES if c["name"] == "short_year"]
    year = TaxYear.of(
        org_with_chart("Short Year Ltd."),
        case["tax_year"],
        dt.date.fromisoformat(case["first_day"]),
    )
    assert year.days == case["expected"]["days"]
    assert year.fraction == Fraction(*case["expected"]["fraction"])
    # The full-year maximum (1,000.00) pro-rated is the fixture's maximum.
    assert year.prorate(D("1000.00")) == D(case["pools"][0]["max_cca"])


@pytest.mark.skip(reason=COMPUTED_LATER)
@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_computed_pools_match_the_worked_answers(case: dict[str, Any]) -> None:
    """Enabled by I-03-T05/T07/T08/T09/T10: register the case's assets and disposals, compute the
    year's pools and compare every column with ``case["pools"]``."""
    raise AssertionError("the pool computation services don't exist yet")


@pytest.mark.skip(reason=COMPUTED_LATER)
def test_partial_claim_keeps_the_unclaimed_ucc() -> None:
    """Enabled by I-03-T16: with the optimal claim of full_claim_loss, the closing UCC is
    ``optimal_claim.closing_ucc`` (10,866.67 + 1,300.00)."""
    raise AssertionError("the UCC carry-forward service doesn't exist yet")
