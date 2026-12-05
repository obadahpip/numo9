"""Building the tax-purpose statements (K-08): the figures of each book, rendered through the
layouts of ``numo9.corptax.statements``.

``build(organisation, report_id, tax_year, view)`` → ``TaxStatement`` (rows in the layout's order
and what the screen shows beside them)."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from numo9.reports.engine import ReportRow

from .statements import SIDE_BY_SIDE, Figures, layout_of, render


@dataclass
class TaxStatement:
    report_id: str
    tax_year: int
    view: str
    start: dt.date
    end: dt.date
    rows: list[ReportRow]
    extras: dict[str, Any] = field(default_factory=dict)


def build(organisation: Any, report_id: str, tax_year: int, view: str) -> TaxStatement:
    from .computation import year_dates

    dates = year_dates(organisation, tax_year)
    width = 3 if view == SIDE_BY_SIDE else 1
    rows = render(layout_of(report_id), Figures(width))
    return TaxStatement(report_id, tax_year, view, dates.start, dates.end, rows)
