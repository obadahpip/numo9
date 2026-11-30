"""FN-02-T13 — the Python ↔ TypeScript parity file of the schedule engine.

``frontend/src/finance/schedule/parity.json`` is written by this module from the **Python engine**
(``numo9.finance.schedule``): full schedules of the reference fixture loans, and what-if
projections (the continuation state the server sends the browser plus the lines the server
computes for each extra amount). The TypeScript port (``frontend/src/finance/schedule/engine.ts``)
must produce the same lines character for character (Vitest ``engine.test.ts``); pytest
(``test_finance_schedule_parity.py``) checks the file is what the engine produces today, so an
engine change without regenerating fails. Regenerate from backend/ with::

    python -m tests.loan_parity --write
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

from numo9.finance.schedule import (
    Continuation,
    Event,
    ExtraPayment,
    RateChange,
    ScheduleLine,
    continuation,
    generate_schedule,
    project,
)
from tests.loan_schedule_helpers import day, load, terms_of

OUT = (
    Path(__file__).resolve().parents[2]
    / "frontend"
    / "src"
    / "finance"
    / "schedule"
    / "parity.json"
)
FULL = (
    "car_loan",
    "equipment_quarterly",
    "mortgage_semi_annual",
    "interest_free",
    "semi_monthly",
    "usd_loan",
    "balloon",
    "interest_only",
    "fixed_principal",
)
HISTORY: dict[str, list[Event]] = {
    "rate_change": [RateChange(day("2027-11-01"), Decimal("0.075"), from_n=13)],
    "early_repayment": [ExtraPayment(day("2027-12-01"), Decimal("5000.00"), from_n=12)],
}
WHAT_IF: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("car_loan", "2027-06-15", ("0", "50.00", "692.88", "10000.00", "40000.00")),
    ("mortgage_semi_annual", "2030-01-20", ("0", "100.00", "1234.56")),
    ("balloon", "2027-01-01", ("0", "300.00")),
    ("fixed_principal", "2027-12-31", ("0", "500.00")),
    ("interest_only", "2027-03-01", ("0", "1000.00")),
    ("semi_monthly", "2027-02-15", ("25.00",)),
    ("usd_loan", "2026-12-01", ("0", "75.25")),
    ("interest_free", "2027-07-01", ("0", "100.00")),
    ("equipment_quarterly", "2027-06-01", ("0", "2500.00")),
    ("rate_change", "2028-01-01", ("0", "100.00")),
    ("early_repayment", "2028-01-01", ("0", "250.00")),
)


def _line(line: ScheduleLine) -> dict[str, Any]:
    return {
        "n": line.n,
        "due": line.due.isoformat(),
        "date": line.date.isoformat(),
        "opening": str(line.opening),
        "payment": str(line.payment),
        "extra": str(line.extra),
        "interest": str(line.interest),
        "principal": str(line.principal),
        "closing": str(line.closing),
        "cumulativeInterest": str(line.cumulative_interest),
    }


def start_json(start: Continuation) -> dict[str, Any]:
    """The continuation as the API sends it to the browser (camelCase, amounts as strings)."""
    return {
        "n": start.n,
        "balance": str(start.balance),
        "cumulativeInterest": str(start.cumulative_interest),
        "periodicRate": str(start.periodic_rate),
        "regular": str(start.regular),
        "paymentType": start.payment_type.value,
        "payments": start.payments,
        "dates": [
            {"n": d.n, "due": d.due.isoformat(), "date": d.date.isoformat()} for d in start.dates
        ],
        "exact": start.exact,
    }


def _schedule(name: str) -> dict[str, Any]:
    data = load(name)
    schedule = generate_schedule(terms_of(data))
    t = data["terms"]
    return {
        "id": name,
        "terms": {
            "principal": t["principal"],
            "nominalRate": t["nominal_rate"],
            "payments": t["payments"],
            "firstPaymentDate": t["first_payment_date"],
            "compounding": t["compounding"],
            "paymentFrequency": t["payment_frequency"],
            "paymentType": t["payment_type"],
            "balloon": t["balloon"],
            "businessDayRoll": t["business_day_roll"],
            "holidays": list(t.get("holidays", [])),
        },
        "periodicRate": str(schedule.periodic_rate),
        "payment": str(schedule.payment),
        "lines": [_line(ln) for ln in schedule.lines],
    }


def _what_if(name: str, as_of: str, extras: Sequence[str]) -> list[dict[str, Any]]:
    terms = terms_of(load(name))
    history = HISTORY.get(name, [])
    baseline = project(terms, history).lines
    kept = sum(1 for ln in baseline if ln.date <= dt.date.fromisoformat(as_of))
    start = continuation(terms, history, kept=baseline[:kept])
    if start is None:
        raise ValueError(f"{name} is paid off on {as_of}")
    out = []
    for amount in extras:
        extra = Decimal(amount)
        events = list(history)
        if extra:
            events.append(ExtraPayment(start.dates[0].due, extra, recurring=True, from_n=start.n))
        lines = project(terms, events, kept=baseline[:kept]).lines[kept:]
        out.append(
            {
                "id": f"{name}@{as_of}+{amount}",
                "start": start_json(start),
                "extra": amount,
                "lines": [_line(ln) for ln in lines],
            }
        )
    return out


def parity() -> dict[str, Any]:
    return {
        "_comment": "Written by backend/tests/loan_parity.py from the Python engine; do not edit.",
        "schedules": [_schedule(name) for name in FULL],
        "whatIf": [case for spec in WHAT_IF for case in _what_if(*spec)],
    }


def dump(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    text = dump(parity())
    if args.write:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(text, encoding="utf-8")
    else:
        print(text[:2000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
