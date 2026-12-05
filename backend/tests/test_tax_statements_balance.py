"""K-08-T05 — net income after tax and the current income tax payable on the tax balance sheet:
the tax book holds no provision, so the tax balance sheet adds the year's income tax (and the
earlier years' provisions) to the payable and takes it from equity — it balances in the tax book.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.corptax.provision import confirm
from numo9.corptax.statement_builder import build
from numo9.corptax.statements import TAX_BS, TAX_IS
from numo9.corptax.versions import compute

from .corptax_compliance import build as build_corporation
from .corptax_compliance import load_cases

pytestmark = pytest.mark.django_db
D = Decimal
CASE = next(case for case in load_cases() if case["name"] == "ccpc_on_basic")


@pytest.fixture
def org() -> Any:
    corporation = build_corporation(CASE)
    compute(corporation, 2026)
    confirm(corporation, 2026, number=1, attested=True)
    return corporation


def values(org: Any, report: str, year: int = 2026) -> dict[str, list[Decimal | None]]:
    return {row.key: row.values for row in build(org, report, year, "tax").rows}


def test_tax_balance_sheet_balances_with_current_tax_payable(org: Any) -> None:
    found = values(org, TAX_BS)
    assert found["account:1010"] == [D("192000.00")]
    assert found["current_tax_payable"] == [D("19883.01")]
    assert "account:2150" not in found  # shown as the current income tax payable
    assert found["retained_earnings"] == [D("-1500.00")]  # the tax-only meals entry on 3200
    income = values(org, TAX_IS)
    assert found["current_year_earnings"] == income["net_income_after_tax"] == [D("158616.99")]
    assert found["total:liabilities"] == [D("19883.01")]
    assert found["total:assets"] == found["total:liabilities_and_equity"] == [D("177000.00")]
    statement = build(org, TAX_BS, 2026, "tax")
    assert not [a for a in statement.extras["alerts"] if a["level"] == "error"]
    assert statement.extras["income_tax"]["payable_account"]["code"] == "2150"
    assert statement.extras["income_tax"]["current_year"] == "19883.01"


def test_next_year_carries_the_earlier_provision(org: Any) -> None:
    found = values(org, TAX_BS, 2027)
    # no 2027 computation: the payable is the 2026 provision, equity after 2026's tax
    assert found["current_tax_payable"] == [D("19883.01")]
    assert found["retained_earnings"] == [D("157116.99")]
    assert found["current_year_earnings"] == [D("0.00")]
    assert found["total:assets"] == found["total:liabilities_and_equity"] == [D("177000.00")]
    statement = build(org, TAX_BS, 2027, "tax")
    assert statement.extras["income_tax"]["earlier_years"] == "19883.01"
    assert statement.extras["tax_line"]["status"] == "none"


def test_paid_instalments_in_the_ledger_reduce_the_payable(org: Any) -> None:
    from .corptax_helpers import journal

    journal(org, [("2150", "18000.00", "0", "both"), ("1010", "0", "18000.00", "both")])
    found = values(org, TAX_BS)
    assert found["current_tax_payable"] == [D("1883.01")]  # = G-08's balance owing
    assert found["total:assets"] == found["total:liabilities_and_equity"] == [D("159000.00")]
