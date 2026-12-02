"""G-04-T11 — compliance fixtures for the QST return (tests/fixtures/compliance/
qst_return_2026.yaml): monthly QST next to quarterly GST/HST, a stub period, a late adjustment
into a filed QST period, and an invoice revision into a filed QST period. Acceptance: 100 % pass
— every return the workflow prepares (or amends) has exactly the hand-written lines, and the
FPZ-500 / GST34 arithmetic holds."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.orgsettings.locks import LockedPeriod
from numo9.sales.period_checks import PeriodRefused
from numo9.tax import returns
from numo9.tax.models import FilingPeriod, TaxReturn
from numo9.tenancy.context import org_context
from tests.qst_helpers import buy, period_of, quebec_books, sell

pytestmark = [pytest.mark.django_db, pytest.mark.compliance]

FIXTURE = Path(__file__).parent / "fixtures" / "compliance" / "qst_return_2026.yaml"
DOCUMENT: dict[str, Any] = yaml.safe_load(FIXTURE.read_text(encoding="utf-8"))
D = Decimal
iso = dt.date.fromisoformat


def test_fixture_covers_the_scenarios_of_the_plan() -> None:
    assert [s["name"] for s in DOCUMENT["scenarios"]] == [
        "monthly_qst_quarterly_gst",
        "qst_stub_period",
        "late_adjustment_into_filed_qst_period",
        "revision_into_filed_qst_period",
    ]


def _registration(books: dict[str, Any], kind: str) -> Any:
    return books["qst" if kind == "qst" else "gst"]


def _file(books: dict[str, Any], kind: str, start: str, number: str) -> None:
    period = period_of(_registration(books, kind), iso(start))
    draft = returns.prepare(period, books["owner"])
    returns.file(returns.review(draft, books["adviser"]), books["owner"], confirmation_no=number)


def _revise(books: dict[str, Any], invoice: Any, quantity: str, reason: str) -> None:
    from numo9.sales.revise import revise
    from numo9.sales.revisions import build_revision

    with org_context(books["org"]):
        invoice.refresh_from_db()
        opened = build_revision(invoice)
    opened.lines[0]["quantity"] = D(quantity)
    opened.reason = reason
    revise(invoice, opened, books["owner"], late_adjustment=True)


def _amend(books: dict[str, Any], kind: str, start: str, reason: str) -> None:
    period = period_of(_registration(books, kind), iso(start))
    with org_context(books["org"]):
        filed = TaxReturn.objects.get(period=period, status="filed")
    amendment = returns.amend(filed, books["adviser"], reason)
    with org_context(books["org"]):
        returns.recalculate(amendment, books["adviser"])


def run(books: dict[str, Any], step: dict[str, Any], invoices: list[Any]) -> None:
    if "file" in step:
        _file(books, step["file"], step["period"], step["confirmation"])
    elif "revise" in step:
        _revise(books, invoices[step["revise"]], step["quantity"], step["reason"])
    elif "amend" in step:
        _amend(books, step["amend"], step["period"], step["reason"])
    else:
        day = iso(step["date"])

        def action() -> None:
            if "sell" in step:
                invoices.append(sell(books, step["sell"], step["code"], day))
            else:
                extra = {"account": books["meals"]} if step.get("account") == "meals" else {}
                buy(books, step["buy"], step["code"], day, step["ref"], **extra)

        if step.get("refused"):
            with pytest.raises((PeriodRefused, LockedPeriod)):
                action()
            return
        with returns.late_adjustments(bool(step.get("late"))):
            action()


def check_arithmetic(kind: str, v: dict[str, Decimal]) -> None:
    if kind == "qst":
        assert v["205"] == v["203"] + v["204"]
        assert v["208"] == v["206"] + v["207"]
        assert v["209"] == v["205"] - v["208"]
        assert v["212"] == v["210"] + v["211"]
        assert v["213"] == v["209"] - v["212"]
        refund, payment = (-v["213"], D("0")) if v["213"] < 0 else (D("0"), v["213"])
        assert (v["214"], v["215"]) == (refund, payment)
    else:
        assert v["109"] == v["103"] + v["104"] - v["106"] - v["107"]
        assert v["113C"] == v["109"] - v["110"] - v["111"] + v["113B"]


@pytest.mark.parametrize("scenario", DOCUMENT["scenarios"], ids=lambda s: str(s["name"]))
def test_scenario(scenario: dict[str, Any]) -> None:
    regs = scenario["registrations"]
    books = quebec_books(
        scenario["name"],
        qst_start=iso(regs["qst"]["start"]),
        qst_frequency=regs["qst"]["frequency"],
        gst_frequency=regs["gst"]["frequency"],
    )
    invoices: list[Any] = []
    for step in scenario["steps"]:
        run(books, step, invoices)
    for kind, want in (scenario.get("periods") or {}).items():
        with org_context(books["org"]):
            periods = list(
                FilingPeriod.objects.filter(
                    registration=_registration(books, kind), end__year=2026
                ).order_by("start")
            )
        if "count" in want:
            assert len(periods) == want["count"], kind
            assert {p.frequency for p in periods} == {want["frequency"]}, kind
        if "first" in want:
            start, end, period_kind = want["first"]
            first = periods[0]
            assert (first.start.isoformat(), first.end.isoformat(), first.kind) == (
                start,
                end,
                period_kind,
            )
    for expected in scenario["returns"]:
        kind = expected["registration"]
        start, end = expected["period"]
        period = period_of(_registration(books, kind), iso(start))
        assert period.end == iso(end), (kind, start)
        with org_context(books["org"]):
            current = returns.current_return(period)
        if current is None or current.status not in ("draft", "reviewed"):
            current = returns.prepare(period, books["owner"])
        if expected.get("entries"):
            current = returns.recalculate(current, books["owner"], entries=expected["entries"])
        if "version" in expected:
            assert current.version == expected["version"], (kind, start)
        got = {line: current.lines[line] for line in expected["lines"]}
        assert got == expected["lines"], (scenario["name"], kind, start)
        values = {k: D(v) for k, v in current.lines.items() if k != "entries"}
        check_arithmetic(kind, values)
