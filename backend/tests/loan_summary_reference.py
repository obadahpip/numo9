"""FN-02-T09 — reference values of the schedule summary, worked out from the **fixture lines**
(``tests/fixtures/finance/loans/*.yaml``, themselves from the two reference calculators) with plain
date-string comparisons — never by the engine's summary service. Written to
``tests/fixtures/finance/schedule_summaries.yaml``; regenerate from backend/ with::

    python -m tests.loan_summary_reference --write

Definitions (FN-02 card): YTD interest = Σ interest of the lines dated from 1 January (calendar) or
from the day after the last fiscal year end (fiscal) up to and including the as-of date; remaining
interest = Σ interest of the lines dated after it; total cost = Σ payments + expensed fees."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

import yaml

from tests import loan_reference_calculators as ref

OUT = ref.FIXTURES.parent / "schedule_summaries.yaml"
HEADER = (
    "# FN-02-T09 — schedule summary reference values. Written by tests/loan_summary_reference.py\n"
    "# from the reference fixture lines (never by the engine); regenerate from backend/ with\n"
    "#   python -m tests.loan_summary_reference --write\n"
)
# (loan fixture, as-of date, fiscal year end MM-DD, expensed fees)
CASES = (
    ("car_loan", "2027-06-15", "03-31", "0.00"),
    ("car_loan", "2026-11-15", "12-31", "0.00"),
    ("car_loan", "2031-11-01", "12-31", "350.00"),
    ("mortgage_semi_annual", "2031-02-28", "06-30", "0.00"),
    ("fixed_principal", "2028-07-01", "12-31", "0.00"),
    ("interest_only", "2027-12-31", "09-30", "0.00"),
    ("equipment_quarterly", "2028-01-15", "10-31", "0.00"),
    ("balloon", "2029-03-14", "02-29", "125.00"),
    ("rate_change", "2028-01-01", "06-30", "0.00"),
    ("loc_daily", "2027-03-01", "02-28", "0.00"),
)


def _fiscal_start(as_of: str, fye: str) -> str:
    """The day after the last fiscal year end strictly before ``as_of`` (MM-DD, Feb 29 → 28)."""
    import calendar
    import datetime as dt

    month, day = (int(x) for x in fye.split("-"))
    year = int(as_of[:4])
    while True:
        last = min(day, calendar.monthrange(year, month)[1])
        end = dt.date(year, month, last)
        if end.isoformat() < as_of:
            return (end + dt.timedelta(days=1)).isoformat()
        year -= 1


def _sum(lines: list[dict[str, Any]], name: str) -> str:
    return str(sum((Decimal(ln[name]) for ln in lines), Decimal("0.00")))


def case(name: str, as_of: str, fye: str, fees: str) -> dict[str, Any]:
    data = yaml.safe_load((ref.FIXTURES / f"{name}.yaml").read_text("utf-8"))
    lines = data["lines"]
    payments = data["expected"].get("payments")
    if data["terms"]["payment_type"] == "line_of_credit":
        headline = None
    elif payments:
        headline = payments[0]
    else:
        headline = lines[0]["payment"]
    fiscal = _fiscal_start(as_of, fye)
    year_start = as_of[:4] + "-01-01"
    made = [ln for ln in lines if ln["date"] <= as_of]
    ahead = [ln for ln in lines if ln["date"] > as_of]
    total_paid = Decimal(_sum(lines, "payment"))
    return {
        "loan": name,
        "as_of": as_of,
        "fiscal_year_end": fye,
        "fees": fees,
        "expected": {
            "payment": headline,
            "count": len(lines),
            "final_payment": lines[-1]["payment"],
            "payoff_date": lines[-1]["date"] if lines[-1]["closing"] == "0.00" else None,
            "total_interest": _sum(lines, "interest"),
            "total_principal": _sum(lines, "principal"),
            "total_paid": str(total_paid),
            "total_cost": str(total_paid + Decimal(fees)),
            "fiscal_year_start": fiscal,
            "interest_ytd_calendar": _sum(
                [ln for ln in made if ln["date"] >= year_start], "interest"
            ),
            "interest_ytd_fiscal": _sum([ln for ln in made if ln["date"] >= fiscal], "interest"),
            "interest_remaining": _sum(ahead, "interest"),
            "remaining_payments": len(ahead),
            "balance": made[-1]["closing"] if made else lines[0]["opening"],
            "next_payment_date": ahead[0]["date"] if ahead else None,
            "next_payment": ahead[0]["payment"] if ahead else None,
        },
    }


def summaries() -> dict[str, Any]:
    return {"cases": [case(*c) for c in CASES]}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    text = yaml.safe_dump(summaries(), sort_keys=False, allow_unicode=True, width=100)
    if args.write:
        OUT.write_text(HEADER + text, encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
