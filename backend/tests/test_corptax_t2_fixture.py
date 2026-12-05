"""G-08-T18 — the T2 fixture corporation (tests/fixtures/compliance/t2/ccpc_on_basic.yaml) computes
to the dollar — to the cent here — step by step, confirms with the provision equal to the total
tax, updates the loss table and feeds K-08 (numo9.corptax.feed).

The expected figures are Numo9's computed expectation; the fixture is marked **pending client
verification** until the client's accountant verifies it (``verification`` in the file — the
accepted completion for client-verified material, as for earlier deliverables)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.corptax.feed import confirmed_tax, is_stale
from numo9.corptax.provision import confirm
from numo9.corptax.versions import compute

from .corptax_compliance import FIXTURES, build, load_cases

pytestmark = [pytest.mark.django_db, pytest.mark.compliance]
D = Decimal
CASE = next(case for case in load_cases() if case["name"] == "ccpc_on_basic")


def test_fixture_metadata_says_pending_client_verification() -> None:
    assert (FIXTURES / "ccpc_on_basic.yaml").exists()
    verification = CASE["verification"]
    assert verification["status"] in ("pending_client_verification", "client_verified")
    if verification["status"] == "client_verified":
        assert verification["verified_by"] and verification["verified_on"]
    else:
        assert verification["verified_by"] is None


@pytest.fixture
def org() -> Any:
    return build(CASE)


def test_t2_fixture_computes_to_the_dollar(org: Any) -> None:
    expected = CASE["expected"]
    version = compute(org, CASE["tax_year"])
    steps = version.steps
    income = steps["income"]
    assert income["accounting_net_income"] == expected["accounting_net_income"]
    assert {a["key"]: a["amount"] for a in income["additions"]} == expected["additions"]
    assert {a["key"]: a["amount"] for a in income["deductions"]} == expected["deductions"]
    assert income["net_income_for_tax"] == expected["net_income_for_tax"]
    assert steps["loss"]["applied"] == expected["loss_applied"]
    assert steps["loss"]["taxable_income"] == expected["taxable_income"]
    federal = steps["federal"]
    assert federal["business_limit"] == expected["business_limit"]
    assert federal["small_business"]["tax"] == expected["federal_small_business"]
    assert federal["general"]["tax"] == expected["federal_general"]
    assert federal["total"] == expected["federal_tax"]
    assert {p["province"]: p["total"] for p in steps["provincial"]["provinces"]} == expected[
        "provincial"
    ]
    balance = steps["balance"]
    assert (balance["total_tax"], balance["paid"], balance["balance"]) == (
        expected["total_tax"],
        expected["paid"],
        expected["balance"],
    )
    assert balance["due_date"] == expected["due_date"]
    instalments = steps["instalments"]
    assert instalments["frequency"] == expected["instalments"]
    assert [[i["due_date"], i["amount"]] for i in instalments["schedule"]] == expected[
        "instalment_schedule"
    ]
    # To the dollar (and the cent) on the version's columns too.
    assert version.total_tax == D(expected["total_tax"])
    assert round(version.total_tax) == round(D(expected["total_tax"]))


def test_t2_fixture_confirms_and_feeds_k08(org: Any) -> None:
    from numo9.assets.cca_models import LossCarryForward
    from numo9.tenancy.context import org_context

    from .corptax_helpers import journal

    expected = CASE["expected"]
    year = CASE["tax_year"]
    assert confirmed_tax(org, year) is None and is_stale(org, year)
    compute(org, year)
    confirmed = confirm(org, year, number=1, attested=True)
    assert confirmed.provision_amount == D(expected["provision_posted"])
    with org_context(org):
        for loss_year, figures in expected["loss_table_after"].items():
            row = LossCarryForward.objects.get(tax_year=int(loss_year))
            assert (row.applied, row.remaining) == (D(figures["applied"]), D(figures["remaining"]))
    fed = confirmed_tax(org, year)
    assert fed is not None
    assert (fed.income_tax, fed.current_tax_payable, fed.provision_posted_total) == (
        D(expected["total_tax"]),
        D(expected["balance"]),
        D(expected["provision_posted"]),
    )
    assert fed.version == 1 and fed.stale is False and fed.stale_reasons == ()
    assert fed.year_end == dt.date(2026, 12, 31) and not is_stale(org, year)
    journal(org, [("1010", "1.00", "0", "both"), ("4000", "0", "1.00", "both")])
    after = confirmed_tax(org, year)
    assert after is not None and after.stale and after.stale_reasons == ("ledger",)
    compute(org, year)
    assert confirmed_tax(org, year).stale_reasons == ("newer_draft",)  # type: ignore[union-attr]
