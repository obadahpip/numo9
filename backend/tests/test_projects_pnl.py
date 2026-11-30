"""J-01-T05 — the project P&L query: revenue, direct cost, time cost and margin by date range.

Acceptance (data): on the fixture of ``tests.project_helpers.pnl_books`` the P&L of each project is
the hand-worked figure — posted lines of the accounting book only (drafts out, a reversal nets to
zero, balance-sheet lines out, lines without a project out), within the date range. Time cost is
0.00 until J-02 registers a source; a registered source is added (the hook is pluggable). The
drill-down total equals the figure.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest

from numo9.projects import pnl
from numo9.projects.pnl import health, project_lines, project_pnl, project_pnls
from numo9.tenancy.context import org_context
from tests.project_helpers import NOV, pnl_books, project

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    return pnl_books()


def test_fixture_pnl_for_november(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        found = project_pnls(date_from=NOV[0], date_to=NOV[1])
    reno, fit = found[books["reno"].pk], found[books["fit"].pk]
    assert (reno.revenue, reno.direct_cost, reno.time_cost) == (D("3750"), D("1200"), D("0"))
    assert (reno.margin, reno.margin_pct) == (D("2550"), D("68.0"))
    assert (fit.revenue, fit.direct_cost, fit.margin, fit.margin_pct) == (
        D("1000"),
        D("800"),
        D("200"),
        D("20.0"),
    )
    assert set(found) == {books["reno"].pk, books["fit"].pk}


def test_whole_life_and_open_ranges(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        life = project_pnl(books["reno"])
        since = project_pnl(books["reno"], date_from=dt.date(2026, 11, 14))
    assert (life.revenue, life.direct_cost, life.margin) == (D("4250"), D("1275"), D("2975"))
    assert (since.revenue, since.direct_cost) == (D("-250"), D("75"))


def test_a_project_without_lines_has_an_empty_pnl(books: dict[str, Any]) -> None:
    idle = project(books["org"], "IDLE-1", "Not started")
    with org_context(books["org"]):
        empty = project_pnl(idle, date_from=NOV[0], date_to=NOV[1])
    assert (empty.revenue, empty.cost, empty.margin, empty.margin_pct) == (D(0), D(0), D(0), None)
    assert empty.as_dict() == {
        "revenue": "0.00",
        "direct_cost": "0.00",
        "time_cost": "0.00",
        "cost": "0.00",
        "margin": "0.00",
        "margin_pct": None,
    }


@pytest.fixture
def timesheets() -> Iterator[list[Any]]:
    calls: list[Any] = []

    def source(ids: list[int], start: Any, end: Any) -> dict[int, Decimal]:
        calls.append((ids, start, end))
        return {pk: D("150.00") for pk in ids}

    pnl.TIME_COST_SOURCES.append(source)
    yield calls
    pnl.TIME_COST_SOURCES.remove(source)


def test_time_cost_comes_from_the_registered_sources(
    books: dict[str, Any], timesheets: list[Any]
) -> None:
    with org_context(books["org"]):
        reno = project_pnl(books["reno"], date_from=NOV[0], date_to=NOV[1])
    assert timesheets == [([books["reno"].pk], NOV[0], NOV[1])]
    assert (reno.time_cost, reno.cost, reno.margin) == (D("150"), D("1350"), D("2400"))
    assert reno.margin_pct == D("64.0")


def test_drill_down_total_equals_the_figure(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        figures = project_pnl(books["reno"], date_from=NOV[0], date_to=NOV[1])
        revenue, revenue_lines = project_lines(
            books["reno"], "revenue", date_from=NOV[0], date_to=NOV[1]
        )
        cost, cost_lines = project_lines(books["reno"], "cost", date_from=NOV[0], date_to=NOV[1])
        assert revenue == figures.revenue and cost == figures.direct_cost
        assert [line.date.day for line in revenue_lines] == [3, 18]
        assert [(line.date.day, line.debit - line.credit) for line in cost_lines] == [
            (4, D("1200")),
            (12, D("300")),
            (13, D("-300")),
        ]


@pytest.mark.parametrize(
    ("margin", "target", "colour"),
    [
        (D("68.0"), D("25"), "good"),
        (D("25.0"), D("25"), "good"),
        (D("20.0"), D("30"), "warning"),
        (D("-0.1"), D("30"), "danger"),
        (D("0.0"), None, "good"),
        (None, D("25"), "none"),
    ],
)
def test_margin_health(margin: Decimal | None, target: Decimal | None, colour: str) -> None:
    assert health(margin, target) == colour
