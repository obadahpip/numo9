"""N-12-T16 — acceptance: switching edition re-computes fixtures correctly.

Acceptance (fixture): a draft fixture run (calculated, not posted) with employees in Ontario,
British Columbia and Quebec is recomputed when a new edition is activated for its pay date, and
every line's values match what the new edition gives — worked by hand for the figure that changed
(EI 1.63 % → 1.70 % outside Quebec) and equal, item for item, to the engine's result on the same
inputs with the new edition's constants. Quebec employment (its own EI rate, unchanged) keeps its
EI; the federal tax moves only by the EI credit (K2). Posted runs never change
(tests/test_payroll_edition_recompute.py).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from numo9.payroll.constants import constants_for
from numo9.payroll.models import PayrollEdition, PayRunLine
from numo9.payroll.population import create_regular_run
from numo9.payroll.runs import calculate
from numo9.payroll.statutory.dto import CalcInput
from numo9.payroll.statutory.engine import calculate_line
from numo9.people.provinces import change_province
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.job_helpers import deliver
from tests.payroll_run_helpers import PERIOD, employee, schedule
from tests.test_payroll_edition_recompute import OCTOBER, editions, load, october_edition

pytestmark = pytest.mark.django_db
D = Decimal
__all__ = ["editions"]  # the fixture, shared with the N-12-T10 test


def fixture_run() -> tuple[Organisation, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    sched = schedule(org)
    employee(org, sched, "Maya", "Chen")  # Ontario
    ben = employee(org, sched, "Ben", "Wong")
    lea = employee(org, sched, "Lea", "Tremblay")
    with org_context(org):
        change_province(ben, "BC", dt.date(2026, 2, 1))
        change_province(lea, "QC", dt.date(2026, 2, 1))
    return org, calculate(create_regular_run(sched, *PERIOD))


def lines(run: Any) -> dict[str, PayRunLine]:
    with org_context(run.organisation):
        return {
            row.worker.legal_first_name: row
            for row in PayRunLine.objects.filter(run=run).select_related("worker")
        }


def amounts(row: PayRunLine) -> dict[str, Decimal]:
    with org_context(row.organisation):
        return {i.code: i.amount for i in row.items.all()}


def test_switching_edition_recomputes_the_fixture_run(
    editions: None, sent: list[dict[str, Any]], tmp_path: Path
) -> None:
    from numo9.payroll.tasks import recompute_drafts_job

    org, run = fixture_run()
    before = {name: amounts(row) for name, row in lines(run).items()}
    assert before["Maya"]["ei"] == before["Ben"]["ei"] == D("42.63")  # 1.63 % × 2,615.38
    assert before["Lea"]["ei"] == D("34.00")  # Quebec EI 1.30 %
    sent.clear()
    load(october_edition(tmp_path))
    report = deliver(
        recompute_drafts_job, next(m for m in sent if m["task"].endswith("recompute_drafts"))
    )
    assert [r["number"] for r in report["recomputed"]] == [run.number]
    october = PayrollEdition.objects.get(name=OCTOBER)
    after = {name: amounts(row) for name, row in lines(run).items()}
    # Hand-worked: EI 1.70 % × 2,615.38 = 44.4615 → 44.46, employer 1.4 × 44.46 = 62.244 → 62.24.
    for name in ("Maya", "Ben"):
        assert (after[name]["ei"], after[name]["ei_employer"]) == (D("44.46"), D("62.24"))
        assert after[name]["cpp"] == before[name]["cpp"]  # CPP figures unchanged
        # Federal: K2 rises by 14 % × 26 × (44.46 − 42.63) = 6.6612 a year → ≈ 0.26 a pay less.
        assert before[name]["federal_tax"] - after[name]["federal_tax"] in (D("0.25"), D("0.26"))
    assert after["Lea"]["ei"] == D("34.00") and after["Lea"]["qpp"] == before["Lea"]["qpp"]
    # Item for item: what the engine gives on the same inputs with the new edition.
    for name, row in lines(run).items():
        assert row.trace["edition"]["id"] == october.pk
        inputs = CalcInput.from_dict(row.trace["inputs"])
        expected = calculate_line(inputs, constants_for(run.pay_date, row.province))
        assert expected.edition_name == OCTOBER
        assert {code: amount for _kind, code, amount in expected.items()} == {
            code: amount for code, amount in after[name].items() if code != "salary"
        }, name
    run.refresh_from_db()
    assert {row["name"] for row in run.constants_snapshot["editions"].values()} == {OCTOBER}
    assert run.net == sum((row.net for row in lines(run).values()), D("0"))
