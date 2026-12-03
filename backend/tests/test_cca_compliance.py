"""I-03-T23 — CCA compliance fixtures: tests/fixtures/compliance/cca/*.yaml (Class 8 half-year,
short year, recapture, terminal loss, AII, full-claim loss; Class 13 straight-line, I-03-T09).

Each fixture holds its inputs (assets added / disposed of by class, net income for tax before CCA,
the tax year) and the hand-worked expected pools — opening UCC, additions, dispositions, half-year
/ AII adjustment, maximum CCA, claim, closing UCC, recapture, terminal loss — with the expected
effect on net income for tax. Rules of the worked answers (Income Tax Regulations Part XI; CRA
T4012 and the Schedule 8 guide): disposition = lesser of proceeds and capital cost; half-year rule
= ½ of net additions out of the base; AII (available for use 2019–2023) = 1.5 × net additions;
max CCA = rate × (UCC before CCA + adjustment), × days / 365 in a short year; negative UCC at the
year end = recapture (income, closing 0); empty class with UCC left = terminal loss (deduction,
closing 0); closing UCC = UCC before CCA − claim.

**Stored pools:** the pools are stored as the fixture states them (entered) and the I-03
services run on them — impact (I-03-T12), optimal claim (T13), posting to the tax book with the
accounting book unchanged (T14), the loss carry-forward (T15), roll-forward of the closing UCC to
the next year (T06), the short-year day fraction (T02), the Schedule 8 feed (T22).

**Computed pools:** the case's assets are registered (additions, AII), its conversion openings
entered and its disposals posted (I-05), the year's pools computed — additions / dispositions
(I-03-T05), half-year rule (T07), AII factor (T08), max CCA with short-year pro-ration and
straight-line classes (T09), recapture / terminal loss (T10) — the case's claims saved, and every
column compared with the worked pools, closing UCC included (T16); the optimal claim of
full_claim_loss leaves the unclaimed 1,300.00 in the UCC.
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


def test_the_fixture_set_is_complete() -> None:
    assert set(IDS) == {
        "aii",
        "class13_straight_line",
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


#: The asset type of each fixture class in the Canadian chart's defaults.
TYPES = {"8": "furniture", "10": "vehicles", "13": "leasehold", "50": "computer"}


def registered(case: dict[str, Any]) -> Any:
    """An organisation whose register holds the case: its additions, conversion openings and
    disposals (module docstring)."""
    from numo9.assets.cca_claims import enter_opening
    from numo9.assets.disposals import DisposalRequest, post_disposal

    from .asset_helpers import default_type
    from .depreciation_helpers import registered_asset

    org = org_with_chart(f"CCA computed {case['name']}")
    year = case["tax_year"]
    if case.get("first_day"):
        ensure_claim_set(org, year, dt.date.fromisoformat(case["first_day"]))
    ni = D(case["ni_before_cca"])
    day = dt.date(year, case["fye"][0], case["fye"][1])
    if ni:
        journal(org, [("1010", str(ni), "0"), ("4000", "0", str(ni))], date=day)
    for row in case["pools"]:
        if row.get("opening_source") == "entered":
            enter_opening(org, year, row["class_no"], D(row["opening_ucc"]))
    for index, item in enumerate(case["assets"]):
        class_no = item["class_no"]
        kind = default_type(org, TYPES.get(class_no, "furniture"))
        if "addition" in item:
            registered_asset(
                org,
                kind,
                name=f"Addition {index}",
                cost=D(item["addition"]),
                cca_class_no=class_no,
                in_service_date=dt.date.fromisoformat(item["in_service"]),
                aii_flag=bool(item.get("aii", False)),
                useful_life_months=item.get("term_months", 84),
            )
        elif "opening_ucc_at_conversion" in item:
            enter_opening(org, year, class_no, D(item["opening_ucc_at_conversion"]))
        elif "disposition_proceeds" in item:
            sold = registered_asset(
                org,
                kind,
                name=f"Disposed {index}",
                cost=D(item["capital_cost"]),
                cca_class_no=class_no,
                in_service_date=dt.date(year - 1, 3, 1),
            )
            if not item.get("class_empty"):
                registered_asset(
                    org,
                    kind,
                    name=f"Kept {index}",
                    cost=D("1.00"),
                    cca_class_no=class_no,
                    in_service_date=dt.date(year - 2, 3, 1),
                )
            post_disposal(
                org,
                sold,
                DisposalRequest(dt.date(year, 6, 30), proceeds=D(item["disposition_proceeds"])),
                today=dt.date(year, 12, 31),
            )
    return org


def claim(org: Any, year: int, claims: dict[str, D]) -> dict[str, Any]:
    from numo9.assets.cca_claims import schedule_pools
    from numo9.assets.cca_posting import save_claims

    schedule_pools(org, year)
    version = ensure_claim_set(org, year).version
    save_claims(org, year, claims, version=version)
    return {pool.class_no: pool for pool in schedule_pools(org, year)}


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_computed_pools_match_the_worked_answers(case: dict[str, Any]) -> None:
    """The register's assets and disposals give the worked pools, column by column."""
    org = registered(case)
    year = case["tax_year"]
    pools = claim(org, year, {row["class_no"]: D(row["claim"]) for row in case["pools"]})
    assert sorted(pools) == sorted(row["class_no"] for row in case["pools"])
    for row in case["pools"]:
        computed = pools[row["class_no"]]
        assert {name: getattr(computed, name) for name in AMOUNTS} == {
            name: D(row[name]) for name in AMOUNTS
        }, (case["name"], row["class_no"])
    # The services read the computed pools like the stored ones.
    assert impact(org, year).ni_after_cca == D(case["expected"]["ni_after_cca"])


def test_partial_claim_keeps_the_unclaimed_ucc() -> None:
    """I-03-T16: with the optimal claim of full_claim_loss (500 / 0 of 1,000 / 800) the closing
    UCC is 1,300.00 higher than with the full claim: 9,500.00 + 2,666.67."""
    (case,) = [c for c in CASES if c["name"] == "full_claim_loss"]
    alternative = case["optimal_claim"]
    org = registered(case)
    pools = claim(org, 2026, {k: D(v) for k, v in alternative["claims"].items()})
    closing = {k: pool.closing_ucc for k, pool in pools.items()}
    assert closing == {k: D(v) for k, v in alternative["closing_ucc"].items()}
    full = sum((D(row["closing_ucc"]) for row in case["pools"]), D("0"))
    assert sum(closing.values(), D("0")) - full == D("1300.00")
    opened = {p.class_no: p.opening_ucc for p in roll_forward(org, 2027)}
    assert opened == {"8": D("9500.00"), "10": D("2666.67")}
