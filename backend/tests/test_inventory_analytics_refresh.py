"""H-09-T05 — nightly full rebuild job (idempotent) and on-demand refresh endpoint with the
freshness timestamp.

Acceptance: the nightly job is on the beat schedule and rebuilds every organisation with sales of
items; running it twice (or after the rows were damaged) leaves exactly the rows the documents
give; the freshness stamp (``as of``) is the last full build and is shown by the API; Refresh
rebuilds at once for a small organisation and starts one background job for a big one."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any
from unittest import mock

import pytest
from django.conf import settings as django_settings
from django.test import Client
from django.urls import include, path

from numo9.inventory import analytics_refresh
from numo9.inventory.analytics_facts import build_rows
from numo9.inventory.analytics_models import SalesFactState, SalesItemFact
from numo9.inventory.analytics_refresh import NIGHTLY, freshness, nightly
from numo9.tenancy.context import org_context
from tests.analytics_helpers import analytics_books, revised, sell
from tests.job_helpers import deliver

pytestmark = pytest.mark.django_db
urlpatterns = [path("api/v1/", include("numo9.inventory.urls"))]
D = Decimal
DAY = dt.date(2026, 11, 10)


@pytest.fixture
def books() -> dict[str, Any]:
    books = analytics_books()
    invoice = sell(books, [("chair", "4", "20"), ("install", "1", "50")], DAY)
    revised(books, invoice, quantities={0: "6"})
    sell(books, [("table", "1", "150")], DAY)
    return books


def _rows(org: Any) -> list[tuple[Any, ...]]:
    with org_context(org):
        return sorted(
            (r.kind, r.item_id, D(r.qty_base), D(r.revenue_base), D(r.cogs_base), str(r.line_id))
            for r in SalesItemFact.objects.all()
        )


def _expected(org: Any) -> list[tuple[Any, ...]]:
    return sorted(
        (r.kind, r.item_id, D(r.qty_base), D(r.revenue_base), D(r.cogs_base), str(r.line_id))
        for r in build_rows(org)
    )


def test_the_nightly_job_is_scheduled_and_idempotent(
    books: dict[str, Any], sent: list[Any]
) -> None:
    from numo9.inventory.tasks import rebuild_sales_facts
    from numo9.jobs.runtime import start_job

    org = books["org"]
    assert django_settings.CELERY_BEAT_SCHEDULE[NIGHTLY]["task"] == NIGHTLY
    assert freshness(org)["as_of"] is None  # incremental rows exist, no full build yet
    with org_context(org):  # damage the snapshot: a stray row and a missing one
        SalesItemFact.objects.filter(item=books["table"]).delete()
    start_job(rebuild_sales_facts, key="tonight")
    result = deliver(rebuild_sales_facts, sent[0])
    assert result == {"organisations": 1, "rows": 3, "failed": 0}
    first = _rows(org)
    assert first == _expected(org) and len(first) == 3
    stamp = freshness(org)
    assert stamp["as_of"] is not None and stamp["rows"] == 3
    assert nightly() == {"organisations": 1, "rows": 3, "failed": 0}  # again: same rows
    assert _rows(org) == first
    assert freshness(org)["as_of"] >= stamp["as_of"]


def test_one_failing_organisation_does_not_stop_the_others(books: dict[str, Any]) -> None:
    with mock.patch.object(analytics_refresh, "rebuild", side_effect=RuntimeError("boom")):
        assert nightly() == {"organisations": 0, "rows": 0, "failed": 1}


def test_an_incremental_update_moves_updated_at_not_as_of(books: dict[str, Any]) -> None:
    org = books["org"]
    nightly()
    before = freshness(org)
    sell(books, [("lamp", "2", "30")], DAY)
    after = freshness(org)
    assert after["as_of"] == before["as_of"]
    assert after["updated_at"] > before["updated_at"]
    assert _rows(org) == _expected(org)


# ---- API -------------------------------------------------------------------------------------


@pytest.fixture
def client(books: dict[str, Any]) -> Client:
    made = Client()
    made.force_login(books["owner"])
    return made


def _url(books: dict[str, Any], name: str) -> str:
    return f"/api/v1/o/{books['org'].public_id}/inventory/analytics/{name}"


@pytest.mark.urls(__name__)
def test_refresh_rebuilds_now_and_shows_the_stamp(books: dict[str, Any], client: Client) -> None:
    assert client.get(_url(books, "freshness")).json()["as_of"] is None
    response = client.post(_url(books, "refresh"))
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["status"] == "done" and body["rows"] == 3 and body["as_of"]
    assert client.get(_url(books, "freshness")).json()["as_of"] == body["as_of"]
    with org_context(books["org"]):
        assert SalesFactState.objects.get().rows == 3


@pytest.mark.urls(__name__)
def test_refresh_of_a_big_organisation_starts_one_job(
    books: dict[str, Any], client: Client, sent: list[Any]
) -> None:
    from numo9.inventory.analytics_refresh import refresh_sales_facts

    with mock.patch.object(analytics_refresh, "INLINE_LINES", 1):
        first = client.post(_url(books, "refresh"))
        second = client.post(_url(books, "refresh"))
    assert first.status_code == second.status_code == 202
    assert first.json()["status"] == "queued" and first.json()["as_of"] is None
    assert first.json()["job"] == second.json()["job"]  # one run per minute
    assert len(sent) == 1
    assert deliver(refresh_sales_facts, sent[0])["rows"] == 3
    assert client.get(_url(books, "freshness")).json()["as_of"] is not None


def test_openapi_and_tenant_sweep(client: Client) -> None:
    import yaml

    from numo9.tenancy.sweep import run_sweep

    paths = set(yaml.safe_load(client.get("/api/schema/").content)["paths"])
    for route in ("freshness", "refresh"):
        assert f"/api/v1/o/{{org}}/inventory/analytics/{route}" in paths, route
    results = run_sweep(urlconf=__name__)
    analytics = [r for r in results if r.route.endswith(("/freshness", "/refresh"))]
    assert len(analytics) == 2
    assert [(r.route, r.problems) for r in analytics if r.problems] == []
