"""R-01-T02 — rate provider interface and the Bank of Canada Valet adapter (HTTP mocked).

Acceptance: a (sandbox) fetch stores the published rates as feed rates; a revised rate replaces
the stored one, a second identical fetch changes nothing; feed errors raise ``RateFeedError``.
"""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import requests

from numo9.currencies.models import FeedRate
from numo9.currencies.providers import (
    BankOfCanadaProvider,
    RateFeedError,
    fetch_and_store,
    get_provider,
    parse_valet,
)

pytestmark = pytest.mark.django_db

FIXTURE = Path(__file__).parent / "fixtures" / "currencies" / "valet_fx_rates_daily.json"
START, END = dt.date(2026, 10, 30), dt.date(2026, 11, 3)


class FakeResponse:
    def __init__(self, body: Any, status: int = 200) -> None:
        self.body, self.status_code = body, status

    def json(self) -> Any:
        if isinstance(self.body, Exception):
            raise self.body
        return self.body


class FakeGet:
    def __init__(self, response: Any) -> None:
        self.response = response
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, url: str, **kwargs: Any) -> Any:
        self.calls.append((url, kwargs))
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def body() -> Any:
    return json.loads(FIXTURE.read_text())


def provider(response: Any) -> tuple[BankOfCanadaProvider, FakeGet]:
    fake = FakeGet(response)
    return BankOfCanadaProvider(http_get=fake, base_url="https://valet.test/valet/"), fake


def test_fetch_requests_the_daily_group_for_the_dates() -> None:
    boc, fake = provider(FakeResponse(body()))
    boc.fetch(START, END)
    url, kwargs = fake.calls[0]
    assert url == "https://valet.test/valet/observations/group/FX_RATES_DAILY/json"
    assert kwargs["params"] == {"start_date": "2026-10-30", "end_date": "2026-11-03"}
    assert kwargs["timeout"] > 0


def test_parse_skips_empty_and_unknown_series() -> None:
    result = parse_valet(body())
    pairs = {(r.date, r.currency): r.rate for r in result.rates}
    assert pairs[(dt.date(2026, 11, 3), "USD")] == Decimal("1.3684")
    assert pairs[(dt.date(2026, 10, 30), "JPY")] == Decimal("0.009112")
    assert (dt.date(2026, 11, 3), "EUR") not in pairs  # empty value
    assert len(result.rates) == 8 and result.skipped == 2  # EUR "" and the unknown FXXXXCAD


def test_sandbox_fetch_stores_feed_rates_idempotently() -> None:
    boc, _ = provider(FakeResponse(body()))
    first = fetch_and_store(boc, START, END)
    assert first.as_dict() == {"created": 8, "updated": 0, "unchanged": 0, "skipped": 2}
    stored = FeedRate.objects.get(provider="boc", date=dt.date(2026, 11, 3), currency="USD")
    assert stored.rate == Decimal("1.3684000000")
    again = fetch_and_store(boc, START, END)
    assert again.as_dict() == {"created": 0, "updated": 0, "unchanged": 8, "skipped": 2}


def test_revised_rate_replaces_the_stored_one() -> None:
    boc, _ = provider(FakeResponse(body()))
    fetch_and_store(boc, START, END)
    revised = body()
    revised["observations"][2]["FXUSDCAD"]["v"] = "1.3690"
    boc, _ = provider(FakeResponse(revised))
    result = fetch_and_store(boc, START, END)
    assert result.updated == 1
    row = FeedRate.objects.get(date=dt.date(2026, 11, 3), currency="USD")
    assert row.rate == Decimal("1.369")


@pytest.mark.parametrize(
    "response",
    [
        requests.ConnectionError("down"),
        FakeResponse({}, status=503),
        FakeResponse(ValueError("not json")),
        FakeResponse({"no": "observations"}),
    ],
)
def test_feed_errors_raise_rate_feed_error(response: Any) -> None:
    boc, _ = provider(response)
    with pytest.raises(RateFeedError):
        boc.fetch(START, END)
    assert FeedRate.objects.count() == 0


def test_registry() -> None:
    assert get_provider("boc").key == "boc"
    with pytest.raises(LookupError):
        get_provider("nope")
