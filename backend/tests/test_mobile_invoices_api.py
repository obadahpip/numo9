"""Y-02-T12/T13/T21 — what the mobile invoice screens need from the invoices API:

- the list's **Revised** tab (current revision ≥ 1) counted in ``tabs`` with the other tabs, from
  the same grouped query (the mobile filter counts equal the web list's), and each row's
  ``currency`` (R-02: foreign amounts are shown with their code);
- the detail's tax per component (``taxes``, as printed), what settled the invoice
  (``payments``: payments, customer credits, credit notes) and ``disputed``;
- "Send reminder" (``POST invoices/<id>/reminders/send``): the preview (``dry_run``), the send
  (logged without a step), refused for a paid or disputed invoice; the route is in the schema."""

from __future__ import annotations

import contextlib
import datetime as dt
from decimal import Decimal
from io import StringIO
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from django.core.management import CommandError, call_command
from django.test import Client
from django.urls import get_resolver
from freezegun import freeze_time

from numo9.banking.services import create_bank_account
from numo9.sales.disputes import set_disputed
from numo9.sales.models import ReminderLog
from numo9.sales.receipts import receive_payment
from numo9.tenancy.context import org_context
from tests.reminder_helpers import invoice, reminder_books
from tests.sales_list_helpers import EXPECTED_TABS, NOW, sales_list_books

pytestmark = pytest.mark.django_db
TORONTO = ZoneInfo("America/Toronto")
DUE = dt.date(2026, 7, 15)


def _client(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def listed() -> dict[str, Any]:
    # Load the URLconf before the clock is frozen: a module it imports builds pydantic models,
    # which can't be built under freezegun (FakeDate) — and a failed import breaks later tests.
    get_resolver().url_patterns  # noqa: B018
    with freeze_time(NOW):
        books = sales_list_books()
    books["client"] = _client(books["owner"])
    books["list"] = f"/api/v1/o/{books['org'].public_id}/invoices"
    return books


@freeze_time(NOW)
def test_revised_tab_counts_and_rows_with_currency(listed: dict[str, Any]) -> None:
    client, base = listed["client"], listed["list"]
    body = client.get(base).json()
    tabs = {t["key"]: (t["count"], t["amount"]) for t in body["tabs"]}
    assert tabs == EXPECTED_TABS
    assert tabs["revised"] == (1, "1017.00")
    assert next(t["label"] for t in body["tabs"] if t["key"] == "revised") == "Revised"
    revised = client.get(base, {"tab": "revised"}).json()
    assert revised["count"] == 1
    (row,) = revised["results"]
    assert row["id"] == str(listed["invoices"]["p5"].public_id)
    assert row["revised"] is True and row["number_display"].endswith("-1")
    assert all(r["currency"] == "CAD" for r in body["results"])
    # Searching inside the tab never changes the counts (the web list's rule).
    searched = client.get(base, {"tab": "revised", "q": "no such thing"}).json()
    assert searched["count"] == 0
    assert {t["key"]: (t["count"], t["amount"]) for t in searched["tabs"]} == EXPECTED_TABS


def test_detail_has_taxes_payments_and_dispute() -> None:
    books = reminder_books()
    inv = invoice(books, "100.00", due=DUE)
    bank = create_bank_account(books["org"], type="chequing", display_name="TD Chequing")
    receive_payment(
        inv.contact,
        bank,
        dt.date(2026, 6, 20),
        Decimal("50.00"),
        books["owner"],
        allocations=[(inv, Decimal("50.00"))],
        reference="CHQ 1042",
    )
    client = _client(books["owner"])
    body = client.get(f"/api/v1/o/{books['org'].public_id}/invoices/{inv.public_id}").json()
    assert body["currency"] == "CAD"
    assert [(t["key"], t["amount"]) for t in body["taxes"]] == [("hst_on", "13.00")]
    assert body["taxes"][0]["name"]
    assert body["payments"] == [
        {
            "kind": "payment",
            "id": body["payments"][0]["id"],
            "date": "2026-06-20",
            "reference": "CHQ 1042",
            "amount": "50.00",
            "discount": "0.00",
        }
    ]
    assert body["disputed"] is False


@pytest.fixture
def reminders() -> dict[str, Any]:
    books = reminder_books()
    books["org"].time_zone = "America/Toronto"
    books["org"].save()
    books["client"] = _client(books["owner"])
    books["base"] = f"/api/v1/o/{books['org'].public_id}/invoices"
    return books


def _send(ctx: dict[str, Any], inv: Any, data: dict[str, Any]) -> Any:
    return ctx["client"].post(
        f"{ctx['base']}/{inv.public_id}/reminders/send", data, content_type="application/json"
    )


def test_manual_reminder_preview_then_send(reminders: dict[str, Any]) -> None:
    inv = invoice(reminders, "100.00", due=DUE)
    with freeze_time(dt.datetime(2026, 7, 22, 10, 0, tzinfo=TORONTO)):
        preview = _send(reminders, inv, {"dry_run": True})
        assert preview.status_code == 200, preview.content
        shown = preview.json()
        assert shown["eligible"] is True and shown["reason"] == ""
        assert shown["template"] == "invoice_reminder_overdue" and shown["offset_days"] == 7
        assert shown["to"] == ["ap@oncustomer.ca"]
        assert inv.number in shown["subject"] and "$113.00" in shown["text"]
        with org_context(reminders["org"]):
            assert not ReminderLog.objects.exists()  # a preview sends nothing

        sent = _send(reminders, inv, {})
        assert sent.status_code == 201, sent.content
        body = sent.json()
        assert (body["log"]["status"], body["log"]["recipients"]) == ("sent", ["ap@oncustomer.ca"])
        assert body["reminders"]["log"][0]["id"] == body["log"]["id"]
        with org_context(reminders["org"]):
            log = ReminderLog.objects.get()
        assert log.step_id is None and log.offset_days == 7
        # A second one by hand is allowed (no step: the daily steps keep their own log).
        assert _send(reminders, inv, {}).status_code == 201


def test_manual_reminder_refused_for_paid_or_disputed(reminders: dict[str, Any]) -> None:
    disputed = invoice(reminders, "100.00", due=DUE)
    set_disputed(disputed, True, reminders["owner"], reason="Wrong quantity")
    refused = _send(reminders, disputed, {})
    assert refused.status_code == 400
    assert refused.json()["code"] == "sales.reminder.disputed"
    preview = _send(reminders, disputed, {"dry_run": True}).json()
    assert (preview["eligible"], preview["reason"]) == (False, "disputed")

    paid = invoice(reminders, "100.00", due=DUE)
    bank = create_bank_account(reminders["org"], type="chequing", display_name="TD Chequing")
    receive_payment(
        paid.contact,
        bank,
        dt.date(2026, 6, 20),
        Decimal("113.00"),
        reminders["owner"],
        allocations=[(paid, Decimal("113.00"))],
    )
    refused = _send(reminders, paid, {})
    assert refused.status_code == 400 and refused.json()["code"] == "sales.reminder.paid"
    with org_context(reminders["org"]):
        assert not ReminderLog.objects.exists()


def test_reminder_send_route_in_schema_and_checks(reminders: dict[str, Any]) -> None:
    schema = StringIO()
    call_command("spectacular", "--format", "openapi-json", stdout=schema)
    assert "/api/v1/o/{org}/invoices/{public_id}/reminders/send" in schema.getvalue()
    # The new route answers 404 to another organisation's user (the sweep's line for it is OK);
    # the command's own exit is not asserted: unrelated non-organisation routes (mobile devices,
    # support, webhooks) are reported on this branch already.
    swept = StringIO()
    with contextlib.suppress(CommandError):
        call_command("tenant_sweep", stdout=swept)
    (line,) = [x for x in swept.getvalue().splitlines() if "/reminders/send" in x]
    assert line.startswith("OK"), line
    call_command("permission_check", stdout=StringIO())
    call_command("check_feature_keys", stdout=StringIO())
