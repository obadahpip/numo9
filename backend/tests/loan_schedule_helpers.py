"""Shared helpers of the FN-02 schedule tests: read a reference fixture
(``tests/fixtures/finance/loans/*.yaml``), turn its terms into engine ``LoanTerms`` and an engine
schedule back into the fixture's line rows."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

import yaml

from numo9.finance.schedule import LoanTerms, ScheduleLine, WeekendCalendar
from tests import loan_reference_calculators as ref

day = dt.date.fromisoformat


def load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load((ref.FIXTURES / f"{name}.yaml").read_text("utf-8"))
    return data


def terms_of(data: dict[str, Any]) -> LoanTerms:
    t = data["terms"]
    return LoanTerms(
        principal=Decimal(t["principal"]),
        nominal_rate=Decimal(t["nominal_rate"]),
        payments=t["payments"],
        first_payment_date=day(t["first_payment_date"]),
        compounding=t["compounding"],
        payment_frequency=t["payment_frequency"],
        payment_type=t["payment_type"],
        balloon=Decimal(t["balloon"]),
        disbursement_date=day(t["disbursement_date"]),
        business_day_roll=t["business_day_roll"],
        currency=t["currency"],
        calendar=WeekendCalendar.with_holidays(day(h) for h in t.get("holidays", [])),
    )


def as_rows(lines: Iterable[ScheduleLine]) -> list[dict[str, str | int]]:
    """Engine lines in the fixture's row shape (``due`` only when rolled, ``extra`` only when
    there is one)."""
    rows: list[dict[str, str | int]] = []
    for line in lines:
        row: dict[str, str | int] = {"n": line.n, "date": line.date.isoformat()}
        if line.due != line.date:
            row["due"] = line.due.isoformat()
        row["opening"] = str(line.opening)
        row["payment"] = str(line.payment)
        extra = getattr(line, "extra", Decimal(0))
        if extra:
            row["extra"] = str(extra)
        for name in ("interest", "principal", "closing", "cumulative_interest"):
            row[name] = str(getattr(line, name))
        rows.append(row)
    return rows
