"""T-01-T17 — 820 Sales Tax split: tax on mixed GST / HST / PST / QST lines shared by component
(non-recoverable PST on purchases left out), the balance split to the cent and the parts always
add up to the 820 balance (property test)."""

from __future__ import annotations

from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from numo9.xero_import.mappers.salestax import ROLES, allocate, split_sales_tax
from tests.xero_import_helpers import parsed_fixture

RATES = parsed_fixture("tax_rates")
LINES = [{**r, "side": "sales"} for r in parsed_fixture("sales_invoices")] + [
    {**r, "side": "purchases"} for r in parsed_fixture("bills")
]


def test_mixed_lines_split_by_component() -> None:
    activity_split = split_sales_tax(RATES, LINES, Decimal("0"))
    activity = activity_split.activity
    # Sales: ON HST 150.28 + 11.70 − 37.57 (credit note) + 0.00; QC 208.90 = GST 69.75 + QST
    # 139.15; BC 54.00 = GST 22.50 + PST 31.50. (Voided INV-0104 is not in the parsed rows.)
    assert activity["gst_hst_payable"] == Decimal("216.66")
    assert activity["qst_payable"] == Decimal("139.15")
    assert activity["pst_payable"] == Decimal("31.50")
    # Bills: ON HST 249.60 + 9.75 − 20.80 (supplier credit); SK GST 18.50 of 40.70.
    assert activity["itc_receivable"] == Decimal("-257.05")
    assert activity_split.excluded == Decimal("22.20")  # SK PST: part of the cost


def test_balance_split_to_the_cent() -> None:
    split = split_sales_tax(RATES, LINES, Decimal("130.26"))
    parts = split.as_suggestion()["parts"]
    assert [p["role"] for p in parts] == list(ROLES)
    assert sum(Decimal(p["amount"]) for p in parts) == Decimal("130.26")
    exact = split_sales_tax(RATES, LINES, sum(split.activity.values(), Decimal("0")))
    assert exact.parts == split.activity  # balance = activity: each part is its own activity
    empty = split_sales_tax(RATES, [], Decimal("-994.17"))
    assert empty.parts == {"gst_hst_payable": Decimal("-994.17")} and empty.notes


@settings(max_examples=300, deadline=None)
@given(
    st.dictionaries(
        st.sampled_from(ROLES),
        st.decimals(min_value=-5000, max_value=5000, places=2, allow_nan=False),
        min_size=1,
    ),
    st.decimals(min_value=-100000, max_value=100000, places=2, allow_nan=False),
)
def test_split_always_sums_to_the_balance(weights: dict[str, Decimal], balance: Decimal) -> None:
    parts = allocate(balance, weights)
    assert sum(parts.values(), Decimal("0")) == balance
    assert all(v == v.quantize(Decimal("0.01")) for v in parts.values())


def test_decision_proposed_for_the_batch(db: None) -> None:
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import Organisation
    from numo9.xero_import.mappers.salestax import balance_of_820, propose_split
    from tests.xero_import_helpers import fixture_batch

    org = Organisation.objects.create(name="Northbay Trail Outfitters")
    batch = fixture_batch(
        org, {"tax_rates": None, "sales_invoices": None, "bills": None, "chart_of_accounts": None}
    )
    with org_context(org):
        assert balance_of_820(batch) == Decimal("0.00")
        decision = propose_split(batch)
        assert decision.source_key == "820:split" and decision.suggestion["split"] is True
        assert "820 Sales Tax" in decision.reason
