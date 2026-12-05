"""Corporate tax rates as effective-dated data (G-08-T02).

``data/corporate_tax_rates_ca.json`` holds the federal and provincial / territorial rates and
business limits seeded from the published 2026 tables — **client to confirm** — with their sources
and notes (what is uncertain is said there, not guessed), and the data rules the computation reads
(``rules()``: the non-capital loss carry-forward period, the balance-due day, the instalment
threshold and the quarterly test).

``seed_corporate_tax_rates(apps)`` inserts the rows that are missing — matched on (jurisdiction,
type, first day) — and never changes a row that is already there (an edited or confirmed rate
survives a re-run), so it is idempotent: a re-run adds 0 rows. It runs from
``manage.py seed_corporate_tax_rates`` and after every ``migrate`` / test flush (``post_migrate``),
like the CCA classes.

**Applying rates to a tax year** — ``period_rate(jurisdiction, rate_type, start, end)`` returns the
rate in force over the tax year: when a rate changes inside the year it is **pro-rated by days**
(Ontario's small business rate 3.2 % to 30 June 2026 and 2.2 % from 1 July 2026 gives
(3.2 × 181 + 2.2 × 184) / 365 for a calendar 2026 year), exactly, as a ``Fraction`` of percent,
with the segments for the screen. The business limit of small-business rows is pro-rated the same
way. A day without a rate is refused (``tax.corporate.rate_missing``, naming the jurisdiction and
the first day missing) — nothing is guessed.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from functools import cache
from pathlib import Path
from typing import Any

from django.utils.translation import gettext as _

SEED_PATH = Path(__file__).parent / "data" / "corporate_tax_rates_ca.json"
#: The denominator of the short-year pro-ration (as for CCA: always 365).
DAYS_IN_YEAR = 365


@cache
def load_rate_seed() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    return data


def rules() -> dict[str, Any]:
    """The data rules of the seed file (loss carry-forward, balance due, instalments)."""
    found: dict[str, Any] = load_rate_seed()["rules"]
    return found


def _day(value: str | None) -> dt.date | None:
    return dt.date.fromisoformat(value) if value else None


def _amount(value: str | None) -> Decimal | None:
    return Decimal(value) if value not in (None, "") else None


def seed_corporate_tax_rates(apps: Any = None) -> int:
    """Insert the seeded rows that are missing; returns how many were added (module docstring)."""
    if apps is None:
        from django.apps import apps as global_apps

        apps = global_apps
    model = apps.get_model("corptax", "CorporateTaxRate")
    existing = set(model.objects.values_list("jurisdiction", "rate_type", "effective_from"))
    rows = []
    for row in load_rate_seed()["rates"]:
        start = _day(row["effective_from"])
        if (row["jurisdiction"], row["rate_type"], start) in existing:
            continue
        rows.append(
            model(
                jurisdiction=row["jurisdiction"],
                rate_type=row["rate_type"],
                rate=Decimal(row["rate"]),
                business_limit=_amount(row["business_limit"]),
                effective_from=start,
                effective_to=_day(row["effective_to"]),
                source=row["source"],
                note=row["note"],
            )
        )
    model.objects.bulk_create(rows)
    return len(rows)


class RateMissing(Exception):
    """No rate of a jurisdiction and type covers a day of the period."""

    code = "tax.corporate.rate_missing"

    def __init__(self, jurisdiction: str, rate_type: str, day: dt.date) -> None:
        from .models import Jurisdiction, RateType

        self.jurisdiction, self.rate_type, self.day = jurisdiction, rate_type, day
        self.message = _(
            "No %(type)s for %(jurisdiction)s on %(day)s: add the rate in the rates screen "
            "before computing."
        ) % {
            "type": str(RateType(rate_type).label).lower(),
            "jurisdiction": str(Jurisdiction(jurisdiction).label),
            "day": day.isoformat(),
        }
        super().__init__(self.message)


@dataclass(frozen=True)
class Segment:
    """One rate row's share of the period."""

    rate: Decimal
    business_limit: Decimal | None
    start: dt.date
    end: dt.date
    rate_id: int

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def as_dict(self) -> dict[str, Any]:
        return {
            "rate": f"{self.rate}",
            "business_limit": None if self.business_limit is None else f"{self.business_limit}",
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "days": self.days,
            "rate_id": self.rate_id,
        }


@dataclass(frozen=True)
class PeriodRate:
    """A rate over a period: exact day-weighted percent and business limit, with its segments."""

    jurisdiction: str
    rate_type: str
    percent: Fraction
    business_limit: Fraction | None
    segments: tuple[Segment, ...]

    @property
    def changes_in_period(self) -> bool:
        return len({segment.rate for segment in self.segments}) > 1

    def as_dict(self) -> dict[str, Any]:
        return {
            "jurisdiction": self.jurisdiction,
            "rate_type": self.rate_type,
            "percent": format_percent(self.percent),
            "business_limit": (
                None if self.business_limit is None else f"{to_money(self.business_limit)}"
            ),
            "segments": [segment.as_dict() for segment in self.segments],
        }


CENT = Decimal("0.01")


def to_money(value: Fraction | Decimal | int) -> Decimal:
    """Half-up to the cent, from an exact fraction."""
    from decimal import ROUND_HALF_UP

    if isinstance(value, Fraction):
        quotient = Decimal(value.numerator) / Decimal(value.denominator)
        return quotient.quantize(CENT, rounding=ROUND_HALF_UP)
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def format_percent(value: Fraction) -> str:
    """A percent for display: up to 4 decimals, trailing zeros dropped (``2.6959``, ``9``)."""
    from decimal import ROUND_HALF_UP

    text = (Decimal(value.numerator) / Decimal(value.denominator)).quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_UP
    )
    return format(text.normalize(), "f")


def period_rate(
    jurisdiction: str, rate_type: str, start: dt.date, end: dt.date, *, rows: Any = None
) -> PeriodRate:
    """The rate of ``jurisdiction`` / ``rate_type`` over ``start`` … ``end`` (module docstring).
    ``rows`` — candidate rows (default: the database's)."""
    from .models import CorporateTaxRate

    if rows is None:
        rows = CorporateTaxRate.objects.filter(
            jurisdiction=jurisdiction, rate_type=rate_type
        ).overlapping(start, end)
    ordered = sorted(
        (
            row
            for row in rows
            if row.jurisdiction == jurisdiction
            and row.rate_type == rate_type
            and row.effective_from <= end
            and (row.effective_to is None or row.effective_to >= start)
        ),
        key=lambda row: row.effective_from,
    )
    segments: list[Segment] = []
    day = start
    for row in ordered:
        if row.effective_from > day:
            break
        last = min(end, row.effective_to or end)
        if last < day:
            continue
        segments.append(
            Segment(
                Decimal(row.rate),
                None if row.business_limit is None else Decimal(row.business_limit),
                day,
                last,
                int(row.pk or 0),
            )
        )
        day = last + dt.timedelta(days=1)
        if day > end:
            break
    if day <= end:
        raise RateMissing(jurisdiction, rate_type, day)
    total = (end - start).days + 1
    percent = sum((Fraction(s.rate) * s.days for s in segments), Fraction(0)) / total
    limits = [s.business_limit for s in segments]
    limit: Fraction | None = None
    if all(value is not None for value in limits):
        limit = (
            sum((Fraction(s.business_limit or 0) * s.days for s in segments), Fraction(0)) / total
        )
    return PeriodRate(jurisdiction, rate_type, percent, limit, tuple(segments))


def check_overlap(row: Any) -> None:
    """Refuse a row whose period overlaps another of the same jurisdiction and type."""
    from .models import CorporateTaxRate, CorptaxError

    end = row.effective_to or dt.date.max
    clash = (
        CorporateTaxRate.objects.filter(jurisdiction=row.jurisdiction, rate_type=row.rate_type)
        .exclude(pk=row.pk)
        .overlapping(row.effective_from, end)
        .first()
    )
    if clash is not None:
        raise CorptaxError.on(
            "effective_from",
            _(
                "This period overlaps the rate in force from %(start)s: end that rate the day "
                "before first."
            ),
            "tax.corporate.rate_overlap",
            start=clash.effective_from.isoformat(),
        )


__all__ = [
    "DAYS_IN_YEAR",
    "PeriodRate",
    "RateMissing",
    "Segment",
    "check_overlap",
    "format_percent",
    "load_rate_seed",
    "period_rate",
    "rules",
    "seed_corporate_tax_rates",
    "to_money",
]
