"""P-04-T12 — gap-13: a recurring invoice is auto-charged once per tick, also after a worker
restart. Acceptance: green.

Scenario (Maple & Pine collects Birch Lane's monthly recurring invoice, 226.00, by PAD):
1. the Jun 1 occurrence is generated and approved, but the worker dies before the queued charge
   task runs (the task is lost) → the hourly tick charges it: ONE debit;
2. the tick runs again the same day (next hour), and the lost task is finally re-delivered after
   the restart (acks_late) → nothing more is charged;
3. a worker killed *after* Stripe accepted the debit but before the row was saved (simulated by
   resetting the row to scheduled) → the next tick finds the day's payment by its idempotency key:
   still one debit;
4. the debit succeeds (webhook) → the invoice is paid once, AR down by exactly 226.00;
5. the Jul 1 occurrence → its own single debit on the tick that day.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal
from typing import Any
from unittest import mock

import pytest
from django.test import override_settings
from freezegun import freeze_time

from numo9.payments import tasks
from numo9.payments.autocollect import run_due
from numo9.payments.models import AutoCollection, OnlinePayment
from numo9.payments.preferences import set_auto_collect
from numo9.sales.receipts import ar_account
from numo9.sales.recurring_invoices import generate_due
from numo9.tenancy.context import org_context
from tests.mandate_helpers import generated, mandate_books, recurring_template, set_up_mandate
from tests.paylink_helpers import intent_event
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, gl_balance

pytestmark = pytest.mark.django_db
D = Decimal
JUN1, JUL1 = dt.date(2026, 6, 1), dt.date(2026, 7, 1)


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def debits() -> list[dict[str, Any]]:
    return [p for n, p in FakeConnectGateway.calls if n == "create_payment_intent"]


def generate_with_lost_task(books: dict[str, Any], day: dt.date, capture: Any) -> list[Any]:
    """Generate the occurrence; the charge task is queued but never runs (worker died)."""
    lost: list[tuple[int, int]] = []
    with (
        mock.patch.object(
            tasks.charge_collection_task, "delay", side_effect=lambda *args: lost.append(args)
        ),
        capture(execute=True),
    ):
        generate_due(books["org"], day)
    assert len(lost) == 1
    return [lost[0]]


@pytest.mark.gap("gap-13")
def test_recurring_invoice_charged_once_per_tick_after_worker_restart(
    django_capture_on_commit_callbacks: Any,
) -> None:
    books = mandate_books()
    org = books["org"]
    set_up_mandate(books)
    template = recurring_template(books)
    set_auto_collect(org, True, template=template)
    with org_context(org):
        before = D(gl_balance(org, ar_account()))
    with freeze_time("2026-06-01 14:00:00"):  # the organisation's Jun 1 (Toronto)
        # 1. approved, task lost → the tick charges once
        [lost] = generate_with_lost_task(books, JUN1, django_capture_on_commit_callbacks)
        assert debits() == []
        assert run_due(JUN1) == {"charged": 1}
        # 2. the tick again, then the re-delivered task after the restart → nothing more
        assert run_due(JUN1) == {}
        assert tasks.charge_collection_task.run(*lost) == "skipped"
        assert len(debits()) == 1
        # 3. killed after Stripe accepted, before the row was saved → still one debit
        [june] = generated(books, template)
        with org_context(org):
            AutoCollection.objects.filter(invoice=june).update(status="scheduled")
        assert run_due(JUN1) == {"already_charged_today": 1}
        assert len(debits()) == 1
        # 4. the debit clears once
        with org_context(org):
            AutoCollection.objects.filter(invoice=june).update(status="processing")
            payment = OnlinePayment.objects.get(invoice=june)
        intent_event(books, payment, "succeeded")
        intent_event(books, payment, "succeeded")
        with org_context(org):
            june.refresh_from_db()
            assert D(gl_balance(org, ar_account())) - before == D("0.00")  # 226 invoiced, 226 paid
            assert OnlinePayment.objects.filter(invoice=june, status="succeeded").count() == 1
        assert june.status == "paid"
    with freeze_time("2026-07-01 14:00:00"):
        # 5. next month: its own single debit
        generate_with_lost_task(books, JUL1, django_capture_on_commit_callbacks)
        assert run_due(JUL1) == {"charged": 1}
        assert run_due(JUL1) == {}
        assert len(debits()) == 2
        keys = {call["idempotency_key"].rsplit(":", 1)[1] for call in debits()}
        assert keys == {JUN1.isoformat(), JUL1.isoformat()}
