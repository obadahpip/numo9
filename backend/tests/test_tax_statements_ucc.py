"""K-08-T06 — the tax balance sheet shows capital assets at UCC (I-03 pools): the UCC lines are
Schedule 8's closing UCC per class; the reconciliation goes from the accounting net book value to
the UCC; what no pool holds is its own line, so the statement still balances."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.assets.cca_feed import schedule8_feed
from numo9.assets.cca_posting import post_claims
from numo9.corptax.statement_builder import build
from numo9.corptax.statements import TAX_BS

from .asset_helpers import org_with_chart
from .cca_helpers import full_claim_pools, ni_500
from .corptax_helpers import journal, t2_books

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def org() -> Any:
    books = org_with_chart()
    ni_500(books)
    full_claim_pools(books)
    return books


def rows(org: Any) -> dict[str, Any]:
    return {row.key: row for row in build(org, TAX_BS, 2026, "tax").rows}


def test_ucc_column_equals_schedule8_closing(org: Any) -> None:
    post_claims(org, 2026)
    feed = schedule8_feed(org, 2026)
    found = rows(org)
    ucc = {key: row.values[0] for key, row in found.items() if key.startswith("ucc:")}
    by_class = {f"ucc:{line.class_no}": line.closing_ucc for line in feed.lines}
    assert {k: v for k, v in ucc.items() if k != "ucc:outside"} == by_class
    assert by_class == {"ucc:8": D("9000.00"), "ucc:10": D("1866.67")}
    assert found["ucc:8"].label.startswith("Class 8") and "closing UCC" in found["ucc:8"].label
    assert not [k for k in found if k.startswith("account:16") or k == "account:1790"]
    total = found["total:capital_assets"].values[0]
    assert total == sum(ucc.values(), D("0.00"))
    assert found["total:assets"].values == found["total:liabilities_and_equity"].values


def test_reconciliation_from_nbv_to_ucc(org: Any) -> None:
    post_claims(org, 2026)
    statement = build(org, TAX_BS, 2026, "tax")
    rec = statement.extras["ucc_reconciliation"]
    assert rec["ucc_total"] == "10866.67" and rec["claim_posted"] is True
    assert D(rec["accounting_nbv"]) + D(rec["book_amortization_removed"]) + D(
        rec["cca_claimed"]
    ) == D(rec["tax_carrying_amount"])
    assert D(rec["tax_carrying_amount"]) - D(rec["ucc_total"]) == D(rec["difference"])
    assert D(rec["cca_claimed"]) == D("-1800.00")  # the posted claim on accumulated CCA
    assert [c["class_no"] for c in rec["classes"]] == ["8", "10"]
    outside = {r.key: r for r in statement.rows}.get("ucc:outside")
    if D(rec["difference"]):
        assert outside is not None and outside.values == [D(rec["difference"])]
        assert "tax_statements.ucc_difference" in [a["code"] for a in statement.extras["alerts"]]
    else:
        assert outside is None


def test_without_pools_the_tax_book_amount_is_outside_the_pools() -> None:
    books = org_with_chart()
    t2_books(books)
    journal(books, [("1600", "50000.00", "0", "both"), ("1010", "0", "50000.00", "both")])
    statement = build(books, TAX_BS, 2026, "tax")
    found = {r.key: r for r in statement.rows}
    rec = statement.extras["ucc_reconciliation"]
    assert rec["classes"] == [] and rec["ucc_total"] == "0.00"
    # land 50,000 + accumulated CCA (15,000) in the tax book; book amortization removed
    assert (rec["accounting_nbv"], rec["book_amortization_removed"], rec["cca_claimed"]) == (
        "38000.00",
        "12000.00",
        "-15000.00",
    )
    assert found["ucc:outside"].values == [D("35000.00")]
    assert found["total:capital_assets"].values == [D("35000.00")]
    assert found["total:assets"].values == found["total:liabilities_and_equity"].values
