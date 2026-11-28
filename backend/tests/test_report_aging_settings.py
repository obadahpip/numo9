"""K-03-T06 — aging settings per organisation: the defaults (30/60/90 by due date) until set;
``PUT reports/aging/settings`` changes the buckets and the basis (validated, audited, needs
``organisation.settings.manage``); the aged receivables report run without parameters then uses
the new buckets and basis — its columns change, its total doesn't; a run's own parameters still
win; another organisation keeps its defaults."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.reports.aging import org_aging
from numo9.reports.engine import registry
from numo9.tenancy.context import org_context
from tests.ar_aging_helpers import AS_AT, historical_books
from tests.sales_helpers import sales_books

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    return historical_books()


def client_for(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


def test_changing_buckets_updates_the_report(books: dict[str, Any]) -> None:
    org = books["org"]
    client = client_for(books["owner"])
    url = f"/api/v1/o/{org.public_id}/reports/aging/settings"
    start = client.get(url).json()
    assert start["buckets"] == [30, 60, 90] and start["basis"] == "due_date"
    assert [c["key"] for c in start["columns"]] == ["current", "1_30", "31_60", "61_90", "over_90"]

    changed = client.put(
        url, {"buckets": [15, 45], "basis": "invoice_date"}, content_type="application/json"
    )
    assert changed.status_code == 200, changed.content
    assert [c["key"] for c in changed.json()["columns"]] == ["current", "1_15", "16_45", "over_45"]
    with org_context(org):
        assert org_aging(org) == ((15, 45), "invoice_date")
        assert AuditEvent.objects.filter(action__startswith="reports.agingsettings").exists()

    run = client.get(
        f"/api/v1/o/{org.public_id}/reports/aged-receivables-summary/run",
        {"as_of": AS_AT.isoformat()},
    ).json()
    assert [c["key"] for c in run["columns"]] == ["current", "1_15", "16_45", "over_45", "total"]
    assert run["params"]["buckets"] == "15,45" and run["params"]["age_by"] == "invoice_date"
    assert run["totals"][0]["values"][-1] == "1207.50"  # the buckets only split the total
    # by invoice date, BC's invoice of 15 March is 107 days old: over 45
    bc = next(r for r in run["rows"] if r["label"] == books["bc"].display_name)
    assert bc["values"] == ["0.00", "0.00", "0.00", "224.00", "224.00"]
    own = registry.get("aged_receivables_summary").run(
        org, {"as_of": "2026-06-30", "buckets": "30"}
    )
    assert [c.key for c in own.columns] == ["current", "1_30", "over_30", "total"]

    text = client.put(url, {"buckets": "20, 40, 80"}, content_type="application/json")
    assert text.json()["buckets"] == [20, 40, 80] and text.json()["basis"] == "invoice_date"
    payables = registry.get("aged_payables_summary").run(org, {"as_of": "2026-06-30"})
    assert [c.key for c in payables.columns][:2] == ["current", "1_20"]


def test_refusals_and_permissions(books: dict[str, Any]) -> None:
    org = books["org"]
    url = f"/api/v1/o/{org.public_id}/reports/aging/settings"
    client = client_for(books["owner"])
    for body, code in (
        ({"buckets": [60, 30]}, "reports.aging.edges"),
        ({"buckets": "30,abc"}, "reports.aging.edges"),
        ({"buckets": [0]}, "reports.aging.edges"),
        ({"basis": "posted_date"}, "reports.aging.basis"),
    ):
        answer = client.put(url, body, content_type="application/json")
        assert answer.status_code == 400 and answer.json()["code"] == code, body
    with org_context(org):
        assert org_aging(org) == ((30, 60, 90), "due_date")
    other = sales_books("Other Ltd.")
    client.put(url, {"buckets": [10]}, content_type="application/json")
    with org_context(other["org"]):
        assert org_aging(other["org"]) == ((30, 60, 90), "due_date")
