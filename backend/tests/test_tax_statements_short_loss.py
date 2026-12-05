"""K-08-T15 — short-year and loss-year fixtures (tests/fixtures/compliance/t2/short_year.yaml and
loss_year.yaml, G-08-T19) through the tax-purpose statements: a short first year shows its own
dates and days with the pro-rated tax; a loss year shows income tax 0.00, the loss carried forward
and — book amortization added back with no CCA claimed — the "no CCA claim yet" warning."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.corptax.provision import confirm
from numo9.corptax.statements import TAX_BS, TAX_IS
from numo9.corptax.statements_api import statement_body
from numo9.corptax.versions import compute

from .corptax_compliance import build, load_cases

pytestmark = [pytest.mark.django_db, pytest.mark.compliance]
D = Decimal
CASES = {case["name"]: case for case in load_cases()}


def confirmed(name: str) -> tuple[Any, dict[str, Any]]:
    case = CASES[name]
    org = build(case)
    compute(org, case["tax_year"])
    confirm(org, case["tax_year"], number=1, attested=True)
    return org, case


def body(org: Any, report: str, view: str = "tax") -> dict[str, Any]:
    return statement_body(org, report, {"tax_year": 2026, "view": view}, today=dt.date(2027, 2, 1))


def rows(data: dict[str, Any]) -> dict[str, list[Decimal]]:
    return {r["key"]: [D(v or "0") for v in r["values"]] for r in data["rows"] if r["values"]}


def codes(data: dict[str, Any]) -> list[str]:
    return [a["code"] for a in data["alerts"]]


def test_short_year() -> None:
    org, case = confirmed("short_year")
    expected = case["expected"]
    data = body(org, TAX_IS)
    assert data["tax_year"] == {
        "year": 2026,
        "start": "2026-07-01",
        "end": "2026-12-31",
        "days": expected["year_days"],
        "is_short": True,
    }
    assert data["header"]["period_label"] == "1 Jul 2026 to 31 Dec 2026"
    found = rows(data)
    assert found["net_income_for_tax"] == [D(expected["net_income_for_tax"])]
    assert found["income_tax"] == [D(expected["total_tax"])]
    assert found["net_income_after_tax"] == [D("259064.38")]  # 300,000.00 − 40,935.62
    line = data["tax_line"]
    assert line["federal"]["small_business"]["tax"] == expected["federal_small_business"]
    assert line["federal"]["general"]["tax"] == expected["federal_general"]
    assert {p["province"]: p["total"] for p in line["provinces"]} == expected["provincial"]
    side = body(org, TAX_IS, "side_by_side")
    assert side["reconciled"] is True
    balance = body(org, TAX_BS)
    assert balance["header"]["period_label"] == "As at 31 Dec 2026"
    bs = rows(balance)
    assert bs["current_tax_payable"] == [D(expected["balance"])]
    assert bs["total:assets"] == bs["total:liabilities_and_equity"] == [D("300000.00")]
    assert "tax_statements.no_cca_claim" not in codes(data)


def test_loss_year() -> None:
    org, case = confirmed("loss_year")
    expected = case["expected"]
    data = body(org, TAX_IS, "side_by_side")
    found = rows(data)
    assert found["net_income_for_tax"] == [
        D(expected["accounting_net_income"]),
        D("5000.00"),
        D(expected["net_income_for_tax"]),
    ]
    assert found["income_tax"] == [D("0.00"), D("0.00"), D("0.00")]
    assert found["net_income_after_tax"][2] == D("-20000.00")
    assert found["account:6500"] == [D("5000.00"), D("-5000.00"), D("0.00")]
    assert "account:6520" not in found  # CCA 0: no claim
    assert {"tax_statements.no_cca_claim", "tax_statements.loss_year"} <= set(codes(data))
    warning = next(a for a in data["alerts"] if a["code"] == "tax_statements.no_cca_claim")
    assert "amortization is added back and CCA is 0.00" in warning["message"]
    assert data["reconciled"] is True
    balance = body(org, TAX_BS)
    losses = balance["loss_carry_forward"]
    after = expected["loss_table_after"][2026]
    assert losses["rows"] == [
        {
            "loss_year": 2026,
            "created": after["created"],
            "applied": after["applied"],
            "remaining": after["remaining"],
            "expires": 2046,
            "usable": True,
            "pending": False,
        }
    ]
    assert losses["available"] == "20000.00"
    bs = rows(balance)
    assert bs["current_tax_payable"] == [D("0.00")]
    assert bs["current_year_earnings"] == [D("-20000.00")]
    assert bs["total:assets"] == bs["total:liabilities_and_equity"]
