"""N-07-T06 — Québec RQ remittance split: QPP / QPP2, QPIP, Québec income tax and the Health
Services Fund (an N-03 employer contribution type of code ``hsf`` with a QC rate — data) on a
separate Revenu Québec remittance of the period.

Acceptance: RQ amounts separate. Fixture (regular remitter, posted through the N-02 services): a
Québec bonus of 1,000.00 paid 18 Dec 2026 — QPP 63.00 (+ employer 63.00), QPIP 4.30 (+ employer
6.02), Québec tax 150.00, EI 13.00 (+ employer 18.20), federal tax 100.00; the HSF type at 1.65 %
with no exemption generates 16.50 at calculation. CRA December: 13.00 + 18.20 + 100.00 = 131.20;
Revenu Québec December: 63.00 + 63.00 + 4.30 + 6.02 + 150.00 + 16.50 = 302.82 (= the CRA row's
``rq_amount``).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.remittances.aggregation import refresh, rq_remittance
from numo9.remittances.models import COMPONENT_FIELDS, RQ_COMPONENT_FIELDS, Remittance
from numo9.tenancy.context import org_context
from tests.payroll_run_helpers import payroll_team
from tests.people_helpers import worker
from tests.remittance_helpers import hsf_type, profile
from tests.yearend_helpers import payroll_org, posted_pay

pytestmark = pytest.mark.django_db

D = Decimal
E, S, X = "earning", "statutory", "employer"
PAY = dt.date(2026, 12, 18)
QUEBEC_BONUS = [
    (E, "bonus", "1000.00"),
    (S, "qpp", "63.00"),
    (S, "qpip", "4.30"),
    (S, "quebec_tax", "150.00"),
    (S, "ei", "13.00"),
    (S, "federal_tax", "100.00"),
    (X, "qpp_employer", "63.00"),
    (X, "qpip_employer", "6.02"),
    (X, "ei_employer", "18.20"),
]


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = payroll_org()
    team = payroll_team(org)
    profile(org, "regular")
    luc = worker(
        org,
        legal_first_name="Luc",
        legal_last_name="Tremblay",
        email="luc.tremblay@mapleandpine.ca",
        province_of_employment="QC",
    )
    return {"org": org, "team": team, "luc": luc}


def post_quebec_bonus(ctx: dict[str, Any]) -> Any:
    return posted_pay(ctx["org"], ctx["team"], ctx["luc"], QUEBEC_BONUS, PAY)


def journal_lines(entry: Any) -> list[tuple[str, str, str]]:
    with org_context(entry.organisation):
        return [
            (line.account.code, f"{line.debit:.2f}", f"{line.credit:.2f}")
            for line in entry.lines.select_related("account").order_by("line_no")
        ]


def test_rq_amounts_are_separate(ctx: dict[str, Any]) -> None:
    hsf_type(ctx["org"])
    pay_run = post_quebec_bonus(ctx)
    with org_context(ctx["org"]):
        hsf = pay_run.lines.get().items.get(code="hsf")
        assert (hsf.kind, hsf.amount) == ("employer", D("16.50"))
    cra = refresh(ctx["org"], PAY)
    assert cra is not None and cra.agency == "cra"
    assert (cra.ei_employee, cra.ei_employer, cra.income_tax, cra.amount) == (
        D("13.00"),
        D("18.20"),
        D("100.00"),
        D("131.20"),
    )
    assert cra.rq_amount == D("302.82")
    rq = rq_remittance(cra)
    assert rq is not None and rq.agency == "rq"
    assert (rq.period_start, rq.period_end, rq.due_date) == (
        dt.date(2026, 12, 1),
        dt.date(2026, 12, 31),
        cra.due_date,
    )
    assert {name: getattr(rq, name) for name in RQ_COMPONENT_FIELDS} == {
        "qpp_employee": D("63.00"),
        "qpp_employer": D("63.00"),
        "qpp2_employee": D("0.00"),
        "qpp2_employer": D("0.00"),
        "qpip_employee": D("4.30"),
        "qpip_employer": D("6.02"),
        "quebec_tax": D("150.00"),
        "hsf": D("16.50"),
    }
    assert rq.amount == D("302.82") == cra.rq_amount
    assert all(getattr(rq, name) == 0 for name in COMPONENT_FIELDS)
    assert all(getattr(cra, name) == 0 for name in RQ_COMPONENT_FIELDS)
    # recalculating is idempotent: still one RQ row
    refresh(ctx["org"], PAY)
    with org_context(ctx["org"]):
        assert Remittance.objects.filter(agency="rq").count() == 1


def test_without_hsf_type_or_quebec_pay(ctx: dict[str, Any]) -> None:
    post_quebec_bonus(ctx)
    cra = refresh(ctx["org"], PAY)
    rq = rq_remittance(cra)  # type: ignore[arg-type]
    assert rq is not None and rq.hsf == D("0.00") and rq.amount == D("286.32")
    ontario = worker(ctx["org"], email="maya@mapleandpine.ca")
    posted_pay(
        ctx["org"],
        ctx["team"],
        ontario,
        [(E, "bonus", "500.00"), (S, "cpp", "29.75"), (S, "ei", "8.15")],
        dt.date(2026, 11, 13),
    )
    november = refresh(ctx["org"], dt.date(2026, 11, 13))
    assert november is not None and november.amount == D("37.90")
    assert rq_remittance(november) is None


def test_pd7a_payment_and_deadline_of_the_rq_remittance(ctx: dict[str, Any]) -> None:
    from numo9.remittances.events import natural_key
    from numo9.remittances.payments import mark_paid
    from numo9.remittances.summary import pd7a
    from tests.loan_posting_helpers import chequing

    hsf_type(ctx["org"])
    post_quebec_bonus(ctx)
    cra = refresh(ctx["org"], PAY)
    assert cra is not None
    rq = rq_remittance(cra)
    assert rq is not None
    summary = pd7a(rq)
    assert summary["agency"] == "rq" and summary["agency_label"] == "Revenu Québec"
    assert [
        (c["key"], c["employee"], c["employer"], c["total"]) for c in summary["components"]
    ] == [
        ("qpp", "63.00", "63.00", "126.00"),
        ("qpp2", "0.00", "0.00", "0.00"),
        ("qpip", "4.30", "6.02", "10.32"),
        ("quebec_tax", "150.00", None, "150.00"),
        ("hsf", None, "16.50", "16.50"),
    ]
    assert summary["amount"] == "302.82" and summary["rq_note"] == ""
    assert [r["amount"] for r in summary["runs"]] == ["302.82"]
    assert pd7a(cra)["rq_remittance"] == str(rq.public_id)
    assert natural_key(rq) == natural_key(cra) + ":rq"
    result = mark_paid(rq, "RQ-2026-12", chequing(ctx["org"]), paid_on=dt.date(2027, 1, 12))
    rq.refresh_from_db()
    assert rq.status == "paid" and rq.paid_amount == D("302.82")
    assert result.payment.allocation == {
        "qpp_payable": "126.00",
        "qpip_payable": "10.32",
        "quebec_tax_payable": "150.00",
        "eht_payable": "16.50",
    }
    lines = journal_lines(result.journal)
    assert sorted(lines[:-1]) == [
        ("2230", "10.32", "0.00"),
        ("2230", "126.00", "0.00"),
        ("2230", "150.00", "0.00"),
        ("2260", "16.50", "0.00"),
    ]
    assert lines[-1][1:] == ("0.00", "302.82")
    cra.refresh_from_db()
    assert cra.paid_amount == D("0.00")
