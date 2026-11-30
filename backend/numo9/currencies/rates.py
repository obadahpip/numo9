"""Exchange-rate resolver (R-01-T04): which rate a document dated *d* uses.

``resolve_rate(organisation, from_currency, date, to_currency=None)`` → ``ResolvedRate``: one
unit of ``from_currency`` is ``rate`` units of ``to_currency`` (the organisation's base currency
by default). Precedence for a day:

1. the same currency → 1 (``identity``);
2. the organisation's own rate for that day — a **manual override** first (R-01-T05), then an
   **imported** rate; a rate entered the other way round (CAD → USD) is used inverted;
3. the **feed** (``FeedRate``, Bank of Canada): foreign → CAD as published, CAD → foreign as its
   inverse, and between two foreign currencies the cross rate through CAD of the same day.

When the document date has no rate (a weekend, a holiday, the feed not run yet) the **prior
business day** is used: the latest earlier day, at most ``FALLBACK_DAYS`` back, that has a rate,
with the same precedence on that day. The result says so (``is_fallback``, ``rate_date``) so the
document header can show "Bank of Canada, 31 Oct 2026 (prior business day)". Nothing within the
window → ``RateMissing`` (``currencies.rate.missing``): the user enters a manual rate.

Derived rates (inverse, cross) are rounded half-up to the stored 10 decimals.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db.models import Count
from django.utils.translation import gettext_lazy as _

from numo9.tenancy.context import org_context

from .models import BANK_OF_CANADA, RATE_DECIMALS, ExchangeRate, FeedRate, RateSource

#: How far back the prior-business-day fallback looks (long weekends + a missed feed night).
FALLBACK_DAYS = 10
CAD = "CAD"
ONE = Decimal(1)
_QUANTUM = ONE.scaleb(-RATE_DECIMALS)

IDENTITY = "identity"
FEED = "feed"
#: Order of the organisation's own sources on a day.
ORG_SOURCES = (RateSource.MANUAL, RateSource.IMPORT)


class RateMissing(ValidationError):
    """No rate for the pair on the date or the prior business days."""


@dataclass(frozen=True)
class ResolvedRate:
    rate: Decimal
    from_currency: str
    to_currency: str
    requested_date: dt.date
    rate_date: dt.date
    source: str  # identity | manual | import | feed
    provider: str = ""

    @property
    def is_fallback(self) -> bool:
        return self.rate_date != self.requested_date

    def as_dict(self) -> dict[str, Any]:
        return {
            "rate": str(self.rate),
            "from": self.from_currency,
            "to": self.to_currency,
            "date": self.requested_date.isoformat(),
            "rate_date": self.rate_date.isoformat(),
            "source": self.source,
            "provider": self.provider,
            "is_fallback": self.is_fallback,
        }


def quantize_rate(value: Decimal) -> Decimal:
    return value.quantize(_QUANTUM, rounding=ROUND_HALF_UP)


def base_currency(organisation: Any) -> str:
    from numo9.orgsettings.service import get_settings

    with org_context(organisation):
        return get_settings(organisation).base_currency


def resolve_rate(
    organisation: Any,
    from_currency: str,
    date: dt.date,
    to_currency: str | None = None,
    *,
    provider: str = BANK_OF_CANADA,
) -> ResolvedRate:
    """The rate a document of ``organisation`` dated ``date`` uses (module docstring)."""
    source_code = from_currency.upper()
    target = (to_currency or base_currency(organisation)).upper()
    if source_code == target:
        return ResolvedRate(ONE, source_code, target, date, date, IDENTITY)
    with org_context(organisation):
        for day in _candidate_days(source_code, target, date, provider):
            found = _on_day(source_code, target, day, provider)
            if found is not None:
                rate, source, used_provider = found
                return ResolvedRate(rate, source_code, target, date, day, source, used_provider)
    raise RateMissing(
        _(
            "There's no exchange rate for %(from)s to %(to)s on %(date)s or the %(days)s days "
            "before. Enter the rate for that date."
        ),
        code="currencies.rate.missing",
        params={"from": source_code, "to": target, "date": date.isoformat(), "days": FALLBACK_DAYS},
    )


def _candidate_days(source: str, target: str, date: dt.date, provider: str) -> list[dt.date]:
    """The document date, then every earlier day of the window that has some rate, latest
    first (one query per table instead of one per day)."""
    earliest = date - dt.timedelta(days=FALLBACK_DAYS)
    pairs = [(source, target), (target, source)]
    days: set[dt.date] = {date}
    org = ExchangeRate.objects.filter(deleted_at__isnull=True, date__gte=earliest, date__lt=date)
    for a, b in pairs:
        days.update(
            org.filter(from_currency=a, to_currency=b).values_list("date", flat=True).distinct()
        )
    feed_codes = [c for c in (source, target) if c != CAD]
    feed = FeedRate.objects.filter(
        provider=provider, date__gte=earliest, date__lt=date, currency__in=feed_codes
    )
    if len(feed_codes) == 1:
        days.update(feed.values_list("date", flat=True).distinct())
    else:  # a cross rate needs both currencies on the same day
        both = feed.values("date").annotate(n=Count("currency", distinct=True)).filter(n=2)
        days.update(row["date"] for row in both)
    return sorted(days, reverse=True)


def _on_day(
    source: str, target: str, day: dt.date, provider: str
) -> tuple[Decimal, str, str] | None:
    for kind in ORG_SOURCES:
        rows = ExchangeRate.objects.filter(deleted_at__isnull=True, date=day, source=kind)
        direct = rows.filter(from_currency=source, to_currency=target).first()
        if direct is not None:
            return quantize_rate(direct.rate), str(kind), ""
        inverse = rows.filter(from_currency=target, to_currency=source).first()
        if inverse is not None:
            return quantize_rate(ONE / inverse.rate), str(kind), ""
    feed = dict(
        FeedRate.objects.filter(
            provider=provider, date=day, currency__in=[source, target]
        ).values_list("currency", "rate")
    )
    feed[CAD] = ONE
    if source in feed and target in feed:
        return quantize_rate(feed[source] / feed[target]), FEED, provider
    return None
