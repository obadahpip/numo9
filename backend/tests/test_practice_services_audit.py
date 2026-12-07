"""O-01-T08 — audit hooks for service and price changes (field diffs).

Acceptance: a price change shows the old and new values in the audit viewer — the service's
history (``GET /api/v1/practice/services/<id>/history``, events in the A-04 viewer's shape) lists
who changed what, field by field, for the service and each of its prices; the events are practice
events (no organisation) and nobody else's practice reads them.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client

from numo9.audit.models import AuditEvent
from numo9.practice import catalogue
from tests.practice_helpers import registered_books
from tests.workspace_helpers import practice, user

pytestmark = pytest.mark.django_db

API = "/api/v1/practice"


def _changes(event: dict[str, Any]) -> dict[str, tuple[Any, Any]]:
    return {c["field"]: (c["old"], c["new"]) for c in event["changes"]}


def test_price_and_field_changes_show_old_and_new(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(catalogue, "today", lambda: dt.date(2026, 12, 6))
    admin = user("oa@lakeview.ca", "Olivia Admin")
    firm = practice("Lakeview CPA", admin)
    registered_books(firm)
    browser = Client()
    browser.force_login(admin)
    created = browser.post(
        f"{API}/services",
        {
            "practice": str(firm.public_id),
            "name": "Monthly bookkeeping",
            "billing_type": "monthly",
            "default_tax_code": "sales.ON.standard",
            "price": "350.00",
        },
        content_type="application/json",
    ).json()
    sid = created["id"]
    browser.patch(f"{API}/services/{sid}", {"name": "Bookkeeping"}, content_type="application/json")
    for amount in ("375.00", "380.00"):  # a future price, then its amount corrected
        browser.post(
            f"{API}/services/{sid}/prices",
            {"amount": amount, "effective_from": "2027-01-01"},
            content_type="application/json",
        )

    events = browser.get(f"{API}/services/{sid}/history").json()["events"]
    by_action = [(e["action"], e["record"]["type"]) for e in events]
    assert by_action == [
        ("practice.serviceprice.updated", "practice.ServicePrice"),  # 375 → 380
        ("practice.serviceprice.created", "practice.ServicePrice"),  # from 2027-01-01
        ("practice.serviceprice.updated", "practice.ServicePrice"),  # current closed
        ("practice.service.updated", "practice.Service"),
        ("practice.serviceprice.created", "practice.ServicePrice"),
        ("practice.service.created", "practice.Service"),
    ]
    corrected, future, closed, renamed = events[0], events[1], events[2], events[3]
    assert _changes(corrected) == {"amount": ("375.00", "380.00")}
    assert corrected["changes"][0]["label"] == "Price"
    assert corrected["record"]["label"] == "Bookkeeping — 2027-01-01"
    assert _changes(future)["amount"] == (None, "375.00")
    assert _changes(closed) == {"effective_to": (None, "2026-12-31")}
    assert _changes(renamed) == {"name": ("Monthly bookkeeping", "Bookkeeping")}
    assert renamed["actor"]["user"]["email"] == "oa@lakeview.ca"
    stored = AuditEvent.platform_events.filter(action__startswith="practice.service")
    assert set(stored.values_list("practice_id", flat=True)) == {firm.pk}
    assert set(stored.values_list("organisation_id", flat=True)) == {None}

    rival_admin = user("boss@rival.ca")
    practice("Rival LLP", rival_admin)
    outsider = Client()
    outsider.force_login(rival_admin)
    assert outsider.get(f"{API}/services/{sid}/history").status_code == 404
