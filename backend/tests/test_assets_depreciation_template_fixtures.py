"""I-02-T14 — client SL/DB template fixtures: tests/fixtures/compliance/depreciation/*.yaml.

Each case takes its accounting-book method from a row of the client template (I-04: parsed and
validated with the template importer, by category) with the case's overrides, and runs the I-02
calculators (``numo9.assets.book.schedule`` with the fiscal years, as the depreciation runs do)
over the case's fiscal years or month ends; every period's charge and closing net book value
must equal the fixture's hand-worked figures to the cent. Acceptance: 100 % of the cases pass.
"""

from __future__ import annotations

import calendar
import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.assets import book
from numo9.assets.template_parser import parse_template
from numo9.assets.template_validation import RowData, validate_template

pytestmark = [pytest.mark.django_db, pytest.mark.compliance]

FIXTURES = Path(__file__).parent / "fixtures" / "compliance" / "depreciation"
DOCUMENTS: list[tuple[str, dict[str, Any]]] = [
    (path.stem, yaml.safe_load(path.read_text(encoding="utf-8")))
    for path in sorted(FIXTURES.glob("*.yaml"))
]
CASES = [(name, document, case) for name, document in DOCUMENTS for case in document["cases"]]
D = Decimal


def _template_rows(document: dict[str, Any]) -> dict[str, RowData]:
    path = (FIXTURES / document["template"]).resolve()
    parsed = parse_template(path.read_bytes(), path.name)
    report = validate_template(parsed, document["tax_year"])
    assert parsed.problems == [] and report.errors == [], [e.as_json() for e in report.errors]
    return {row.category: row for row in report.rows}


def _year_end(year: int, month: int, day: int) -> dt.date:
    return dt.date(year, month, min(day, calendar.monthrange(year, month)[1]))


def _fiscal_year(day: dt.date, month: int, last: int) -> book.Period:
    end = _year_end(day.year, month, last)
    if day > end:
        end = _year_end(day.year + 1, month, last)
    start = _year_end(end.year - 1, month, last) + dt.timedelta(days=1)
    return book.Period(start, end)


def _settings(row: RowData, case: dict[str, Any]) -> book.BookSettings:
    cost = D(case["cost"])
    residual_pct = D(case.get("residual_pct", row.residual_pct))
    method = row.book_method
    return book.BookSettings(
        cost=cost,
        residual=book.cents(cost * residual_pct / 100),
        method=method,  # type: ignore[arg-type]
        in_service_date=dt.date.fromisoformat(case["in_service"]),
        rate=D(case["rate"]) if "rate" in case else row.rate,
        life_months=int(case.get("life_months", row.life_months or 0)) or None,
        convention=case.get("convention", row.convention),
        disposal_date=dt.date.fromisoformat(case["disposal"]) if "disposal" in case else None,
    )


def _periods(case: dict[str, Any]) -> tuple[list[book.Period], list[book.Period], list[Any]]:
    month, last = (int(part) for part in str(case.get("fiscal_year_end", "12-31")).split("-"))
    if "years" in case:
        periods = [_fiscal_year(_year_end(y, month, last), month, last) for y, *_ in case["years"]]
        return periods, periods, case["years"]
    periods = []
    for end, *_ in case["months"]:
        day = dt.date.fromisoformat(end)
        periods.append(book.Period(day.replace(day=1), day))
    years = sorted({_fiscal_year(p.end, month, last) for p in periods}, key=lambda p: p.start)
    return periods, years, case["months"]


@pytest.mark.parametrize(
    ("document", "case"),
    [(document, case) for _name, document, case in CASES],
    ids=[f"{name}:{case['name']}" for name, _document, case in CASES],
)
def test_client_template_case(document: dict[str, Any], case: dict[str, Any]) -> None:
    row = _template_rows(document)[case["category"]]
    settings = _settings(row, case)
    periods, years, expected = _periods(case)
    charges = book.schedule(settings, periods, years=years)
    got = [[f"{c.charge:.2f}", f"{c.closing_nbv:.2f}"] for c in charges]
    assert got == [[str(charge), str(nbv)] for _period, charge, nbv in expected], case["name"]
    if case.get("months") and periods[-1].end == years[-1].end:
        # Monthly runs to the year end add up to one annual period (the runs' guarantee).
        annual = book.schedule(settings, years, years=years)
        assert sum(c.charge for c in charges) == sum(c.charge for c in annual)


def test_fixtures_are_unconfirmed_client_assumptions() -> None:
    assert DOCUMENTS, "no fixture file"
    for _name, document in DOCUMENTS:
        assert document["confirmed"] is False
        assert (FIXTURES / document["template"]).resolve().is_file()
        assert len(document["cases"]) >= 1
