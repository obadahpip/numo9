"""Block 17 of an ROE from the final pay (N-09-T04; docs/payroll/roe.md "Block 17 from the final
pay").

**The final pay** — the worker's pay-run lines (the runs ``autofill.lines_of`` reads: posted, or
calculated / submitted / approved) that pay the separation: a **termination** run (N-02 off-cycle),
the **regular run** whose period ends on or after the last day for which paid (block 11 — the run
in which the termination date falls) and any other off-cycle run paid on or after it.

From those lines, by item code (``final_pay`` section of ``data/roe_reference.json`` — data, each
mapping to confirm with Service Canada ROE Web guide):

- **17A vacation pay** — the ``vacation_pay`` items (N-13: "Vacation pay on termination", or typed)
  as one line with code 2 "Paid because no longer working". A vacation pay item generated each pay
  by a worker's recurring pay item (N-03, ``source`` set) in a regular run is vacation pay included
  with each pay: it stays in insurable earnings (15B / 15C), not in 17A;
- **17B statutory holiday pay** — ``stat_holiday_pay`` items of an off-cycle run or typed by a
  person (N-13's generated holiday pay only pays holidays while still employed — before block 11),
  dated with the statutory holidays of the line's province observed after block 11 (within
  ``stat_holiday_search_days``): the item's quantity (holidays, default 1) takes that many, the
  amount split evenly (the cent left over on the last). Without such a holiday the amount is
  ordinary earnings;
- **17C other monies** — items whose code maps to a 17C code (severance E00, pay in lieu of notice
  Y00, retiring allowance R00, banked overtime T00…), one line per code with the amounts summed.

``separation_amount(line, last_day_paid)`` is the ``autofill.SEPARATION_PROVIDERS`` provider: the
**insurable** part of those items (item treatment, N-03) leaves the pay period's 15C amount — ROE
Web reports separation monies in block 17, never in 15B / 15C. ``final_pay_blocks(worker, values)``
is the ``prefill.PREFILL_PROVIDERS`` provider (after ``autofill.payroll_history``, which gives
block 11) returning ``payments`` — the lines ``create_roe`` writes as ``ROEPayment`` rows.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from .seed import load_reference

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def rules() -> dict[str, Any]:
    """The ``final_pay`` section of the reference data."""
    data: dict[str, Any] = load_reference()["final_pay"]
    return data


@dataclass(frozen=True)
class SeparationItem:
    """One final-pay item reported in block 17."""

    block: str  # 17A | 17B | 17C
    code: str  # the ROE code ("" for 17B)
    item: Any


def is_final(line: Any, last_day_paid: dt.date) -> bool:
    """The line pays the separation (module docstring)."""
    from numo9.payroll.models import PayRunType

    run = line.run
    if run.run_type == PayRunType.TERMINATION:
        return True
    if run.run_type == PayRunType.REGULAR:
        return bool(run.period_end >= last_day_paid)
    return bool(run.pay_date >= last_day_paid)


def separation_items(line: Any, last_day_paid: dt.date) -> list[SeparationItem]:
    """The line's items reported in block 17 (module docstring)."""
    from numo9.payroll.models import PayItemKind, PayRunType

    if not is_final(line, last_day_paid):
        return []
    data = rules()
    vacation = set(data["vacation_item_codes"])
    holiday = set(data["stat_holiday_item_codes"])
    others: dict[str, str] = data["other_monies"]
    regular = line.run.run_type == PayRunType.REGULAR
    found: list[SeparationItem] = []
    for item in line.items.filter(kind=PayItemKind.EARNING).order_by("sort", "id"):
        if item.code in vacation:
            if regular and item.source_id is not None:
                continue  # included with each pay (recurring N-03 item)
            found.append(SeparationItem("17A", str(data["vacation_code"]), item))
        elif item.code in holiday:
            if regular and not item.manual:
                continue  # N-13 generated: holidays before the last day paid
            found.append(SeparationItem("17B", "", item))
        elif item.code in others:
            found.append(SeparationItem("17C", others[item.code], item))
    return found


def _holidays_after(line: Any, last_day_paid: dt.date) -> list[dt.date]:
    from numo9.holidays.services import HolidayCalendarMissing, holidays_between

    if not line.province:
        return []
    days = int(rules()["stat_holiday_search_days"])
    start = last_day_paid + dt.timedelta(days=1)
    try:
        found = holidays_between(
            start, last_day_paid + dt.timedelta(days=days), line.province, line.organisation
        )
    except HolidayCalendarMissing:
        return []
    return sorted({h.observed_on for h in found if h.observed_on >= start})


def _holiday_lines(item: Any, dates: list[dt.date]) -> list[tuple[dt.date, Decimal]]:
    """Split a statutory holiday pay item over its holidays (module docstring)."""
    count = int(item.quantity) if item.quantity and int(item.quantity) > 0 else 1
    taken = dates[:count]
    if not taken:
        return []
    total = money(Decimal(item.amount))
    share = money(total / len(taken))
    rows = [(day, share) for day in taken[:-1]]
    rows.append((taken[-1], total - share * (len(taken) - 1)))
    return rows


def _reported(line: Any, last_day_paid: dt.date) -> list[tuple[SeparationItem, Decimal]]:
    """Separation items with the amount block 17 takes (17B only when a holiday dates it)."""
    out: list[tuple[SeparationItem, Decimal]] = []
    dates: list[dt.date] | None = None
    for row in separation_items(line, last_day_paid):
        if row.block == "17B":
            if dates is None:
                dates = _holidays_after(line, last_day_paid)
            if not _holiday_lines(row.item, dates):
                continue
        out.append((row, Decimal(row.item.amount)))
    return out


def separation_amount(line: Any, last_day_paid: dt.date) -> Decimal:
    """``autofill.SEPARATION_PROVIDERS``: the insurable part of the line's block 17 items."""
    from numo9.payroll.treatment import treatment_of

    total = ZERO
    for row, amount in _reported(line, last_day_paid):
        if treatment_of(row.item).insurable:
            total += amount
    return total


def payments(worker: Any, first_day: dt.date, last_day_paid: dt.date) -> list[dict[str, Any]]:
    """Block 17A / 17B / 17C lines of the final pay (module docstring)."""
    from .autofill import lines_of

    vacation: dict[str, Decimal] = {}
    holidays: dict[dt.date, Decimal] = {}
    others: dict[str, Decimal] = {}
    for line in lines_of(worker, first_day):
        dates: list[dt.date] | None = None
        for row, amount in _reported(line, last_day_paid):
            if row.block == "17A":
                vacation[row.code] = vacation.get(row.code, ZERO) + amount
            elif row.block == "17C":
                others[row.code] = others.get(row.code, ZERO) + amount
            else:
                if dates is None:
                    dates = _holidays_after(line, last_day_paid)
                for day, share in _holiday_lines(row.item, dates):
                    holidays[day] = holidays.get(day, ZERO) + share
    out: list[dict[str, Any]] = []
    for code, amount in sorted(vacation.items()):
        if amount > 0:
            out.append({"block": "17A", "code": code, "amount": money(amount)})
    for day, amount in sorted(holidays.items()):
        if amount > 0:
            out.append({"block": "17B", "code": "", "start_date": day, "amount": money(amount)})
    for code, amount in sorted(others.items()):
        if amount > 0:
            out.append({"block": "17C", "code": code, "amount": money(amount)})
    return out


def final_pay_blocks(worker: Any, values: dict[str, Any]) -> dict[str, Any]:
    """``PREFILL_PROVIDERS`` provider: ``payments`` (block 17) from the final pay."""
    last_day = values.get("last_day_paid")
    first_day = values.get("first_day_worked") or worker.hire_date
    if last_day is None:
        return {}
    rows = payments(worker, first_day, last_day)
    return {"payments": rows} if rows else {}
