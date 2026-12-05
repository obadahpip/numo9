"""K-08-T14 — the T2 fixture corporation end to end (tests/fixtures/compliance/t2/
ccpc_on_basic.yaml, G-08-T18): accounting net income → Schedule 1 adjustments → net income for
tax → income tax on the tax-purpose statements reproduce the fixture's known answer, and every
line reconciles. Figures are the fixture's ``expected`` block (pending client verification, as the
fixture itself); the statements add only what follows from it: the booked provision equals the
total tax (confirmed), so accounting NI after it is 180,000.00 − 19,883.01 = 160,116.99 and net
income after tax is 178,500.00 − 19,883.01 = 158,616.99."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from numo9.corptax.provision import confirm
from numo9.corptax.statements import TAX_BS, TAX_IS
from numo9.corptax.statements_api import statement_body
from numo9.corptax.versions import compute

from .corptax_compliance import build, load_cases
from .purchase_helpers import member

pytestmark = [pytest.mark.django_db, pytest.mark.compliance]
D = Decimal
CASE = next(case for case in load_cases() if case["name"] == "ccpc_on_basic")
EXPECTED = CASE["expected"]


@pytest.fixture
def org() -> Any:
    corporation = build(CASE)
    compute(corporation, CASE["tax_year"])
    confirm(corporation, CASE["tax_year"], number=1, attested=True)
    return corporation


def body(org: Any, report: str, view: str) -> dict[str, Any]:
    return statement_body(
        org, report, {"tax_year": CASE["tax_year"], "view": view}, today=dt.date(2027, 2, 1)
    )


def by_key(data: dict[str, Any]) -> dict[str, list[Decimal]]:
    return {r["key"]: [D(v or "0") for v in r["values"]] for r in data["rows"] if r["values"]}


def test_accounting_ni_to_tax_reproduces_the_known_answer(org: Any) -> None:
    data = body(org, TAX_IS, "side_by_side")
    rows = by_key(data)
    total_tax = D(EXPECTED["total_tax"])
    accounting_ni, adjustments, tax_ni = rows["net_income_for_tax"]
    # 1. accounting NI (after the booked provision) + the provision = the fixture's accounting NI
    assert accounting_ni + total_tax == D(EXPECTED["accounting_net_income"])
    # 2. Schedule 1 by category = the fixture's, plus the booked provision added back (line 101)
    groups = {g["key"]: (g["kind"], D(g["amount"])) for g in data["adjustments"]}
    expected_groups = {
        **{k: ("addition", D(v)) for k, v in EXPECTED["additions"].items()},
        **{k: ("deduction", D(v)) for k, v in EXPECTED["deductions"].items()},
        "income_tax_expense": ("addition", total_tax),
    }
    assert groups == expected_groups
    assert adjustments == sum(
        (amount if kind == "addition" else -amount for kind, amount in groups.values()), D("0")
    )
    # 3. net income for tax
    assert tax_ni == D(EXPECTED["net_income_for_tax"])
    assert D(data["schedule1"]["tax_net_income"]) == tax_ni
    # 4. income tax from the confirmed computation (federal + provincial)
    assert rows["income_tax"] == [D("0.00"), total_tax, total_tax]
    line = data["tax_line"]
    assert D(line["federal_tax"]) == D(EXPECTED["federal_tax"])
    assert {p["province"]: p["total"] for p in line["provinces"]} == EXPECTED["provincial"]
    assert D(line["taxable_income"]) == D(EXPECTED["taxable_income"])
    assert D(line["loss_applied"]) == D(EXPECTED["loss_applied"])
    assert D(line["current_tax_payable"]) == D(EXPECTED["balance"])
    assert line["due_date"] == EXPECTED["due_date"]
    assert rows["net_income_after_tax"][2] == tax_ni - total_tax == D("158616.99")
    # every line reconciles; no error
    for key, values in rows.items():
        assert values[0] + values[1] == values[2], key
    assert data["reconciled"] is True and not [a for a in data["alerts"] if a["level"] == "error"]
    assert data["stale"]["stale"] is False and line["status"] == "confirmed"


def test_tax_balance_sheet_of_the_fixture(org: Any) -> None:
    data = body(org, TAX_BS, "tax")
    rows = by_key(data)
    assert rows["current_tax_payable"] == [D(EXPECTED["total_tax"])]  # instalments not posted
    assert rows["total:assets"] == rows["total:liabilities_and_equity"]
    losses = data["loss_carry_forward"]["rows"]
    after = EXPECTED["loss_table_after"]
    assert [(r["loss_year"], r["applied"], r["remaining"]) for r in losses] == [
        (int(year), figures["applied"], figures["remaining"]) for year, figures in after.items()
    ]
    side = body(org, TAX_BS, "side_by_side")
    assert side["reconciled"] is True


def test_same_answer_through_the_api(org: Any) -> None:
    client = APIClient()
    client.force_authenticate(member(org, "owner@maple.ca", "owner"))
    response = client.get(
        f"/api/v1/o/{org.public_id}/reports/tax-statements/is",
        {"tax_year": str(CASE["tax_year"]), "view": "side_by_side"},
    )
    assert response.status_code == 200
    rows = {r["key"]: r["values"] for r in response.json()["rows"]}
    assert rows["net_income_for_tax"][2] == EXPECTED["net_income_for_tax"]
    assert rows["income_tax"][2] == EXPECTED["total_tax"]
