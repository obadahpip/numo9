"""D-09-T11 — performance budget: the invoices list p95 < 1 s on 10,000 invoices.

``seed_sales_list`` fills one organisation with 10,000 invoices over every tab; the owner opens
the list the ways people do — every tab, sorted by amount due, customer and due date, a search by
name, number and amount, a deep page, "Show voided" — and the sales overview's cards. Every
answer is a 200 with at most 50 rows (server pagination) and the queries of a one-row page (no
query per row); the 95th percentile of the timed runs stays under the budget. The load test is
``tools/perf/k6/invoices-list.js`` (``make perf-invoices``: p95 < 1 s with 10 users).
"""

from __future__ import annotations

import math
import time
from io import StringIO

import pytest
from django.core.management import call_command
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext, override_settings

from numo9.accounts.models import User
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db
BUDGET_SECONDS = 1.0
INVOICES = 10_000
#: Queries a page may add to a one-row page (none per row: 50 rows cost what 1 row costs).
EXTRA_QUERIES = 2
LIST_QUERIES = [
    {},
    {"tab": "draft"},
    {"tab": "awaiting_approval"},
    {"tab": "awaiting_payment"},
    {"tab": "overdue"},
    {"tab": "paid"},
    {"tab": "void"},
    {"tab": "credit_notes"},
    {"tab": "awaiting_payment", "sort": "-amount_due"},
    {"tab": "all", "sort": "customer"},
    {"tab": "overdue", "sort": "due_date"},
    {"q": "maple"},
    {"q": "SEED-004242"},
    {"q": "1130"},
    {"page": "150"},
    {"show_voided": "1", "sort": "-total"},
]
OVERVIEW_SECTIONS = ["tiles", "aging", "customers", "quotes"]


def p95(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


@override_settings(DEBUG=True)
def test_invoice_list_p95_under_one_second_on_10000_invoices() -> None:
    call_command("seed_sales_list", "--invoices", str(INVOICES), stdout=StringIO())
    organisation = Organisation.objects.get(name="Sales Seed Studio Inc.")
    client = Client()
    client.force_login(User.objects.get(email="seed-sales@numo9.test"))
    base = f"/api/v1/o/{organisation.public_id}"
    first = client.get(f"{base}/invoices").json()
    assert first["count"] == next(t["count"] for t in first["tabs"] if t["key"] == "all")
    assert sum(t["count"] for t in first["tabs"] if t["key"] in ("all", "void")) == INVOICES
    assert next(t["count"] for t in first["tabs"] if t["key"] == "overdue") > 0

    with CaptureQueriesContext(connection) as one_row:
        assert client.get(f"{base}/invoices", {"page_size": "1"}).status_code == 200
    budget = len(one_row.captured_queries) + EXTRA_QUERIES
    timings: list[float] = []
    for _round in range(3):
        for params in LIST_QUERIES:
            with CaptureQueriesContext(connection) as queries:
                started = time.perf_counter()
                response = client.get(f"{base}/invoices", params)
                timings.append(time.perf_counter() - started)
            assert response.status_code == 200, params
            assert len(response.json()["results"]) <= 50, params
            assert len(queries.captured_queries) <= budget, (params, len(queries), budget)
    list_p95 = p95(timings)
    assert list_p95 < BUDGET_SECONDS, (list_p95, sorted(timings)[-5:])

    overview: list[float] = []
    for _round in range(3):
        for section in OVERVIEW_SECTIONS:
            started = time.perf_counter()
            response = client.get(f"{base}/sales/overview", {"section": section})
            overview.append(time.perf_counter() - started)
            assert response.status_code == 200, section
    tiles = client.get(f"{base}/sales/overview", {"section": "tiles"}).json()["tiles"]
    listed = {t["key"]: t["count"] for t in client.get(f"{base}/invoices").json()["tabs"]}
    assert all(tile["count"] == listed[tile["key"]] for tile in tiles)  # gap-06 at scale
    assert p95(overview) < BUDGET_SECONDS, sorted(overview)[-5:]
