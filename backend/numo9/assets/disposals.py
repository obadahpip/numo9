"""Disposals (I-05): the sale, scrap, trade-in or loss of a fixed asset in both books.

**Catch-up amortization** (I-05-T03) — before anything leaves the books the asset is amortized to
the disposal date (the card's rule "catch-up depreciation to disposal date posted first"):
``catch_up(organisation, asset, disposal_date)`` continues from where the depreciation runs left
the asset (``runs.positions``: after its last posted run line, else from the register start or its
first month) through the I-02 calculators (``runs.asset_line`` → ``book.schedule``: the same
monthly periods inside the fiscal years, the same declining-balance year basis), with the asset's
``disposal_date`` set so its **last month** follows the convention (``book.stop_month``): full
month — the disposal month is amortized in full (disposed 20 Nov → November counts); half month —
disposed on the 1st…15th the month isn't amortized, after the 15th it is. So the catch-up is, to
the cent, what the runs would have charged for those months — "charge to date = schedule" — and a
disposal before any run charges every month since the asset's first month.

A posted run that already charged the asset for a month **after** its last month (a disposal dated
before months that are posted) is refused naming the run (``assets.disposal.after_run``): the run
is rolled back first (I-02-T08), then the disposal takes its place.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from .book import ZERO, BookSettings, IncompleteSettings, stop_month
from .models import FixedAsset

#: Refusals answered with HTTP 409 by the API (the state of the books, not the input).
CONFLICT_CODES = frozenset(
    {
        "assets.disposal.after_run",
        "assets.disposal.locked",
        "assets.disposal.not_registered",
    }
)


class DisposalRefused(ValidationError):
    """A disposal can't be previewed, posted or reversed (code ``assets.disposal.…``)."""


def refuse(message: str, code: str, **params: Any) -> DisposalRefused:
    return DisposalRefused(message % params if params else message, code=code)


def human_date(day: dt.date) -> str:
    from .runs import human_date as run_date

    return run_date(day)


@dataclass(frozen=True)
class CatchUp:
    """The amortization charged to the disposal date (module docstring)."""

    #: First and last day of the months charged (None when nothing is charged).
    start: dt.date | None
    end: dt.date | None
    months: int
    amount: Decimal
    #: Accumulated amortization before the catch-up (where the runs left the asset) and after it.
    accumulated_before: Decimal
    accumulated: Decimal
    #: Accumulated amortization at the start of the fiscal year of the asset's last month (the
    #: declining-balance year basis the rest of a partially disposed asset continues on).
    year_opening: Decimal | None
    #: The first day of the first month not amortized (``book.stop_month``).
    stop: dt.date
    #: The period end of the asset's last posted run line, if any.
    last_run_end: dt.date | None


def book_settings(asset: FixedAsset, disposal_date: dt.date | None = None) -> BookSettings:
    """The asset's accounting-book settings, ending on ``disposal_date``."""
    try:
        settings = BookSettings.of(asset)
    except IncompleteSettings as missing:
        raise refuse(
            _("%(asset)s can't be amortized to the disposal date: %(fields)s missing."),
            "assets.disposal.incomplete",
            asset=str(asset),
            fields=", ".join(missing.fields),
        ) from missing
    return replace(settings, disposal_date=disposal_date) if disposal_date else settings


def catch_up(organisation: Any, asset: FixedAsset, disposal_date: dt.date) -> CatchUp:
    """The asset's amortization from its position to ``disposal_date`` (module docstring)."""
    from .runs import FiscalYears, asset_line, month_end, positions

    settings = book_settings(asset, disposal_date)
    position = positions(organisation, [asset])[asset.pk]
    stop = stop_month(disposal_date, settings.convention)
    assert stop is not None  # noqa: S101 — a disposal date always stops the asset
    if position.last_end is not None and position.last_end >= stop:
        raise refuse(
            _(
                "Depreciation of %(asset)s is posted to %(posted)s, after its last month before a "
                "disposal on %(date)s. Roll back the depreciation runs after %(last)s first, then "
                "post the disposal."
            ),
            "assets.disposal.after_run",
            asset=str(asset),
            posted=human_date(position.last_end),
            date=human_date(disposal_date),
            last=human_date(stop - dt.timedelta(days=1)),
        )
    accumulated = Decimal(position.accumulated)
    line = asset_line(
        asset, settings, position, month_end(disposal_date), FiscalYears(organisation)
    )
    if line is None:
        year_opening = (
            Decimal(position.year_opening) if position.year_opening is not None else accumulated
        )
        return CatchUp(
            None, None, 0, ZERO, accumulated, accumulated, year_opening, stop, position.last_end
        )
    return CatchUp(
        start=line.period_start,
        end=stop - dt.timedelta(days=1),
        months=line.months,
        amount=line.amount,
        accumulated_before=accumulated,
        accumulated=line.closing_accumulated,
        year_opening=line.year_opening_accumulated,
        stop=stop,
        last_run_end=position.last_end,
    )


__all__ = ["CONFLICT_CODES", "CatchUp", "DisposalRefused", "catch_up"]
