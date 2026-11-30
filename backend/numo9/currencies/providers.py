"""Exchange-rate providers (R-01-T02).

A **provider** publishes daily rates: ``fetch(start, end)`` returns ``PublishedRate`` rows — the
value of one unit of a currency in CAD on a day — and raises ``RateFeedError`` when the feed can't
be read (network, HTTP status, a body that isn't what the provider publishes). ``store_rates``
writes them as ``FeedRate`` rows (platform data, once for every organisation), idempotently: a
rate the provider revises for a day replaces the stored one.

``BankOfCanadaProvider`` (``boc``, the default source) reads the Valet API group
``FX_RATES_DAILY`` (``/valet/observations/group/FX_RATES_DAILY/json``): one observation per
business day, series ``FX<CUR>CAD`` (``FXUSDCAD`` → USD), published around 16:30 ET. Days the
Bank does not publish (weekends, holidays) have no observation; the resolver (R-01-T04) falls back
to the prior business day. Series of currencies outside the ISO list, empty values and values
that aren't positive numbers are skipped (and counted).

``get_provider(key)`` returns a provider from ``PROVIDERS``. The Valet base URL and the request
timeout come from settings (``NUMO9_FX_BOC_URL``, ``NUMO9_FX_TIMEOUT``).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol

import requests
from django.conf import settings
from django.db import transaction

from numo9.contacts.validators import ISO_4217

from .models import BANK_OF_CANADA, RATE_DECIMALS, FeedRate

DEFAULT_BOC_URL = "https://www.bankofcanada.ca/valet"
DEFAULT_TIMEOUT = 15.0
_QUANTUM = Decimal(1).scaleb(-RATE_DECIMALS)


class RateFeedError(Exception):
    """The provider's feed could not be read (retryable: the job tries again)."""


@dataclass(frozen=True)
class PublishedRate:
    """One unit of ``currency`` is ``rate`` CAD on ``date``."""

    date: dt.date
    currency: str
    rate: Decimal


@dataclass(frozen=True)
class FetchResult:
    rates: list[PublishedRate]
    skipped: int = 0


class RateProvider(Protocol):
    key: str
    label: str

    def fetch(self, start: dt.date, end: dt.date) -> FetchResult: ...


HttpGet = Callable[..., Any]


class BankOfCanadaProvider:
    """The Bank of Canada Valet API, daily FX rates (module docstring)."""

    key = BANK_OF_CANADA
    label = "Bank of Canada"
    group = "FX_RATES_DAILY"

    def __init__(self, *, http_get: HttpGet | None = None, base_url: str | None = None) -> None:
        self._get = http_get or requests.get
        self.base_url = (
            base_url or getattr(settings, "NUMO9_FX_BOC_URL", "") or DEFAULT_BOC_URL
        ).rstrip("/")

    def url(self) -> str:
        return f"{self.base_url}/observations/group/{self.group}/json"

    def fetch(self, start: dt.date, end: dt.date) -> FetchResult:
        if end < start:
            raise ValueError("end is before start")
        try:
            response = self._get(
                self.url(),
                params={"start_date": start.isoformat(), "end_date": end.isoformat()},
                timeout=float(getattr(settings, "NUMO9_FX_TIMEOUT", DEFAULT_TIMEOUT)),
                headers={"Accept": "application/json"},
            )
        except requests.RequestException as exc:
            raise RateFeedError(f"Bank of Canada Valet unreachable: {type(exc).__name__}") from exc
        status = int(getattr(response, "status_code", 0))
        if status != 200:
            raise RateFeedError(f"Bank of Canada Valet answered HTTP {status}")
        try:
            body = response.json()
        except ValueError as exc:
            raise RateFeedError("Bank of Canada Valet answered something that isn't JSON") from exc
        return parse_valet(body)


def parse_valet(body: Any) -> FetchResult:
    """``FetchResult`` of a Valet ``observations`` body (``RateFeedError`` if malformed)."""
    observations = body.get("observations") if isinstance(body, dict) else None
    if not isinstance(observations, list):
        raise RateFeedError("Bank of Canada Valet body has no observations")
    rates: list[PublishedRate] = []
    skipped = 0
    for observation in observations:
        if not isinstance(observation, dict):
            skipped += 1
            continue
        try:
            day = dt.date.fromisoformat(str(observation.get("d", "")))
        except ValueError:
            skipped += 1
            continue
        for series, cell in observation.items():
            if series == "d":
                continue
            code = _series_currency(series)
            value = _value(cell)
            if code is None or value is None:
                skipped += 1
                continue
            rates.append(PublishedRate(date=day, currency=code, rate=value))
    return FetchResult(rates=rates, skipped=skipped)


def _series_currency(series: str) -> str | None:
    if len(series) == 8 and series.startswith("FX") and series.endswith("CAD"):
        code = series[2:5]
        if code in ISO_4217 and code != "CAD":
            return code
    return None


def _value(cell: Any) -> Decimal | None:
    raw = cell.get("v") if isinstance(cell, dict) else None
    if raw in (None, ""):
        return None
    try:
        value = Decimal(str(raw))
    except InvalidOperation:
        return None
    if not value.is_finite() or value <= 0:
        return None
    return value.quantize(_QUANTUM)


@dataclass(frozen=True)
class StoreResult:
    created: int
    updated: int
    unchanged: int
    skipped: int

    def as_dict(self) -> dict[str, int]:
        return {
            "created": self.created,
            "updated": self.updated,
            "unchanged": self.unchanged,
            "skipped": self.skipped,
        }


@transaction.atomic
def store_rates(provider_key: str, result: FetchResult) -> StoreResult:
    """Write ``result`` as ``FeedRate`` rows of ``provider_key`` (idempotent)."""
    created = updated = unchanged = 0
    for published in result.rates:
        row, made = FeedRate.objects.get_or_create(
            provider=provider_key,
            date=published.date,
            currency=published.currency,
            defaults={"rate": published.rate},
        )
        if made:
            created += 1
        elif row.rate != published.rate:
            row.rate = published.rate
            row.save(update_fields=["rate", "fetched_at"])
            updated += 1
        else:
            unchanged += 1
    return StoreResult(created, updated, unchanged, result.skipped)


def fetch_and_store(provider: RateProvider, start: dt.date, end: dt.date) -> StoreResult:
    """Fetch ``start``…``end`` from ``provider`` and store it."""
    return store_rates(provider.key, provider.fetch(start, end))


PROVIDERS: dict[str, Callable[[], RateProvider]] = {BANK_OF_CANADA: BankOfCanadaProvider}


def get_provider(key: str = BANK_OF_CANADA) -> RateProvider:
    try:
        return PROVIDERS[key]()
    except KeyError:
        raise LookupError(f"Unknown exchange-rate provider {key!r}") from None
