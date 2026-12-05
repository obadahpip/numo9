"""K-08-T07 — the loss carry-forward disclosure block: 1,300.00 on the full-claim fixture; losses
applied by later years are given back as at the year end; a pending loss of the year shows from
the computation."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.assets.cca_posting import post_claims
from numo9.corptax.feed import loss_carry_forward
from numo9.corptax.provision import confirm
from numo9.corptax.statement_builder import build
from numo9.corptax.statements import TAX_BS, TAX_IS
from numo9.corptax.versions import compute

from .asset_helpers import org_with_chart
from .cca_helpers import full_claim_pools, ni_500
from .corptax_compliance import build as build_corporation
from .corptax_compliance import load_cases
from .corptax_helpers import journal

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def full_claim() -> Any:
    books = org_with_chart()
    ni_500(books)
    full_claim_pools(books)
    return books


def test_full_claim_fixture_shows_1300(full_claim: Any) -> None:
    post_claims(full_claim, 2026)
    block = build(full_claim, TAX_BS, 2026, "tax").extras["loss_carry_forward"]
    assert block["available"] == "1300.00"
    assert block["rows"] == [
        {
            "loss_year": 2026,
            "created": "1300.00",
            "applied": "0.00",
            "remaining": "1300.00",
            "expires": 2046,
            "usable": True,
            "pending": False,
        }
    ]
    income = build(full_claim, TAX_IS, 2026, "tax")
    assert income.extras["loss_carry_forward"]["available"] == "1300.00"


def test_pending_loss_of_the_year_from_the_draft(full_claim: Any) -> None:
    compute(full_claim, 2026)  # the claim isn't posted: G-08 deducts it as pending
    block = loss_carry_forward(full_claim, 2026)
    assert [(r.loss_year, r.remaining, r.pending) for r in block.rows] == [
        (2026, D("1300.00"), True)
    ]
    statement = build(full_claim, TAX_IS, 2026, "tax")
    assert "tax_statements.loss_year" in [a["code"] for a in statement.extras["alerts"]]
    assert {r.key: r.values for r in statement.rows}["income_tax"] == [D("0.00")]


def test_later_application_is_given_back_as_at_the_year_end(full_claim: Any) -> None:
    post_claims(full_claim, 2026)
    compute(full_claim, 2026)
    confirm(full_claim, 2026, number=1, attested=True)
    journal(
        full_claim,
        [("1010", "1000.00", "0", "both"), ("4000", "0", "1000.00", "both")],
        date=dt.date(2027, 6, 30),
    )
    compute(full_claim, 2027)
    confirm(full_claim, 2027, number=1, attested=True)
    at_2026 = loss_carry_forward(full_claim, 2026)
    assert [(r.applied, r.remaining) for r in at_2026.rows] == [(D("0.00"), D("1300.00"))]
    at_2027 = loss_carry_forward(full_claim, 2027)
    assert [(r.applied, r.remaining) for r in at_2027.rows] == [(D("1000.00"), D("300.00"))]
    assert at_2027.available == D("300.00")


def test_t2_fixture_loss_applied_in_the_year() -> None:
    case = next(c for c in load_cases() if c["name"] == "ccpc_on_basic")
    org = build_corporation(case)
    compute(org, 2026)
    confirm(org, 2026, number=1, attested=True)
    rows = loss_carry_forward(org, 2026).rows
    assert [(r.loss_year, r.applied, r.remaining, r.expires) for r in rows] == [
        (2024, D("8500.00"), D("0.00"), 2044)
    ]
    assert [(r.applied, r.remaining) for r in loss_carry_forward(org, 2025).rows] == [
        (D("0.00"), D("8500.00"))
    ]
