"""I-05-T12 — disposal compliance fixtures: tests/fixtures/compliance/disposals/*.yaml (sale at a
gain, sale at a loss, scrap, partial, capital gain), each correct in **both books**.

Each fixture holds the asset (straight-line, full month), the depreciation runs posted before the
disposal, the class pool, the disposal and the hand-worked answer: the catch-up, cost and
accumulated amortization removed, NBV and gain / loss (accounting book); the capital cost,
disposition (lesser of proceeds and capital cost), capital gain and the class's UCC after (tax
book); the journal line by line with its book; the effect on net income in each book. The rules of
the worked answers: catch-up to the disposal date with the asset's convention first (I-02
calculators); a partial disposal removes its share of the cost and accumulated amortization still
carried; disposition = lesser of proceeds and capital cost (ITA s. 13(21), Schedule 8); proceeds
above capital cost are a capital gain; recapture / terminal loss wait for the year end (I-03).

For every case the posted disposal must give the expected figures and journal, net income must
move by the expected amount in each book (the disposal's date only), the pool must hold the
disposition, the register must still tie to the GL, the disposal schedule (I-05-T11) must tie to
the GL in both books, and reversing the disposal must restore every balance of both books.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.assets.disposal_report import posted_disposals
from numo9.assets.disposals import DisposalRequest, post_disposal, reverse_disposal
from numo9.assets.models import CCAPool, FixedAsset
from numo9.assets.reconciliation import reconcile
from numo9.assets.runs import post_run
from numo9.ledger.balances import balances
from numo9.ledger.models import Book, JournalEntry
from numo9.ledger.period_close import net_income
from numo9.reports.engine import registry
from numo9.tenancy.context import org_context

from .asset_helpers import org_with_chart, posted_journal
from .cca_helpers import pool
from .depreciation_helpers import registered_asset

pytestmark = [pytest.mark.django_db, pytest.mark.compliance]

FIXTURES = Path(__file__).parent / "fixtures" / "compliance" / "disposals"
CASES: list[dict[str, Any]] = [
    yaml.safe_load(path.read_text(encoding="utf-8")) for path in sorted(FIXTURES.glob("*.yaml"))
]
IDS = [case["name"] for case in CASES]
D = Decimal
TODAY = dt.date(2026, 12, 31)


def test_the_fixture_set_is_complete_and_consistent() -> None:
    assert set(IDS) == {"sale_gain", "sale_loss", "scrap", "partial", "capital_gain"}
    for case in CASES:
        book, tax = case["expected"]["accounting"], case["expected"]["tax"]
        proceeds = D(case["disposal"]["proceeds"])
        nbv = D(book["cost_removed"]) - D(book["accum_removed"])
        assert D(book["nbv"]) == nbv, case["name"]
        assert D(book["gain_loss"]) == proceeds - nbv, case["name"]
        assert D(tax["disposition"]) == min(proceeds, D(tax["capital_cost"])), case["name"]
        assert D(tax["capital_gain"]) == max(D(0), proceeds - D(tax["capital_cost"])), case["name"]
        for name in ("accounting", "tax"):  # the worked journal balances in each book
            lines = [
                (D(debit), D(credit))
                for _code, debit, credit, line_book in case["expected"]["journal"]
                if line_book in ("both", name)
            ]
            assert sum(d for d, _ in lines) == sum(c for _, c in lines), (case["name"], name)


def books(case: dict[str, Any]) -> tuple[Any, Any]:
    org = org_with_chart(f"Disposal {case['name']}")
    spec = case["asset"]
    asset = registered_asset(
        org,
        name=spec["name"],
        cost=D(spec["cost"]),
        in_service_date=dt.date.fromisoformat(spec["in_service_date"]),
        useful_life_months=spec["useful_life_months"],
        cca_class_no=spec["cca_class_no"],
    )
    posted_journal(org, [("1620", spec["cost"], "0"), ("1010", "0", spec["cost"])])
    if case.get("runs_to"):
        post_run(org, dt.date.fromisoformat(case["runs_to"]), today=TODAY)
    row = case["pool"]
    pool(
        org,
        case["expected"]["tax"]["tax_year"],
        row["class_no"],
        opening_ucc=row["opening_ucc"],
        closing_ucc=row["opening_ucc"],
        opening_source="entered",
    )
    return org, asset


def both_books(org: Any) -> tuple[dict[int, D], dict[int, D]]:
    with org_context(org):
        return balances(Book.ACCOUNTING, organisation=org), balances(Book.TAX, organisation=org)


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_disposal_is_correct_in_both_books(case: dict[str, Any]) -> None:
    org, asset = books(case)
    expected = case["expected"]
    day = dt.date.fromisoformat(case["disposal"]["date"])
    before = both_books(org)
    request = DisposalRequest(
        disposal_date=day,
        kind=case["disposal"]["kind"],
        proceeds=D(case["disposal"]["proceeds"]),
        cost_pct=D(case["disposal"]["cost_pct"]),
    )
    disposal = post_disposal(org, asset, request, today=TODAY)

    book, tax = expected["accounting"], expected["tax"]
    assert (
        disposal.catch_up,
        disposal.cost_disposed,
        disposal.accum_disposed,
        disposal.nbv_disposed,
        disposal.gain_loss,
    ) == tuple(
        D(book[k]) for k in ("catch_up", "cost_removed", "accum_removed", "nbv", "gain_loss")
    )
    assert (disposal.tax_year, disposal.cca_class_no) == (tax["tax_year"], tax["class_no"])
    assert (disposal.capital_cost, disposal.tax_disposition, disposal.capital_gain) == (
        D(tax["capital_cost"]),
        D(tax["disposition"]),
        D(tax["capital_gain"]),
    )
    assert disposal.has_capital_gain is (D(tax["capital_gain"]) > 0)
    with org_context(org):
        entry = JournalEntry.objects.get(pk=disposal.journal_id)
        lines = [
            [line.account.code, f"{line.debit:.2f}", f"{line.credit:.2f}", line.book]
            for line in entry.lines.select_related("account").order_by("line_no")
        ]
        status = FixedAsset.objects.get(pk=asset.pk).status
        fed = CCAPool.objects.get(tax_year=tax["tax_year"], class_no=tax["class_no"])
        accounting_ni = net_income(org, Book.ACCOUNTING, day, day)
        tax_ni = net_income(org, Book.TAX, day, day)
    assert lines == expected["journal"]
    assert status == expected["asset_status"]
    assert (accounting_ni, tax_ni) == (
        D(expected["net_income"]["accounting"]),
        D(expected["net_income"]["tax"]),
    )
    assert fed.dispositions == D(tax["disposition"])
    assert fed.ucc_before_cca == D(tax["ucc_after"])
    assert reconcile(org, TODAY).balanced  # the register still ties to the GL
    for report_book in ("accounting", "tax"):  # so does the disposal schedule, in both books
        ran = registry.get("asset_disposals").run(
            org, {"date_from": day, "date_to": day, "book": report_book}
        )
        assert ran.alerts == [], (case["name"], report_book)
        assert len(ran.rows) == 1
    if "next_run" in expected:
        nxt = expected["next_run"]
        ran_next = post_run(org, dt.date.fromisoformat(nxt["period_end"]), today=TODAY)
        assert ran_next.run.total == D(nxt["amount"])
        assert reconcile(org, TODAY).balanced
    else:
        # Undo restores every balance of both books, the asset and the pool.
        reverse_disposal(disposal, reason="Compliance fixture reversal")
        assert both_books(org) == before
        with org_context(org):
            assert FixedAsset.objects.get(pk=asset.pk).status == "registered"
            back = CCAPool.objects.get(tax_year=tax["tax_year"], class_no=tax["class_no"])
            assert back.dispositions == D("0.00")
        assert posted_disposals(org, day, day) == []
