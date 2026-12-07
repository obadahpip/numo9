"""G-09-T37 — concurrency: 20 parallel pay requests for one obligation → exactly 1 payment.

Real threads, real transactions: 20 browsers POST ``/payments/`` for the same obligation at the
same instant (a barrier releases them together), each on its own database connection, so the
row lock on the obligation, the partial unique index (one in-flight payment per obligation) and
the unique idempotency key are what stop duplicates — not the test client's single transaction.

Such a test commits for real and the test database is **flushed** afterwards (pytest-django
``transaction=True``), which would wipe the seeded platform data of a shared, reused test
database. It therefore runs only on a **dedicated throw-away database**: set
``NUMO9_CONCURRENCY_DB=1`` and point ``DATABASE_URL`` at a database used for nothing else, e.g.::

    psql …/postgres -c 'CREATE DATABASE test_numo9_d_conc TEMPLATE numo9_d'
    DATABASE_URL=postgres://numo9:numo9@localhost:5432/numo9_d_conc NUMO9_CONCURRENCY_DB=1 \\
        pytest --reuse-db -p no:cacheprovider tests/test_taxpayments_concurrency.py

Without the variable it is skipped (and the deterministic race of the payment service —
``tests/test_taxpayments_idempotency.py`` — still runs everywhere).
"""

from __future__ import annotations

import os
import threading
from typing import Any

import pytest
from django.db import connection
from django.test import Client
from freezegun import freeze_time

from numo9.taxpayments.models import TaxPayment, TaxPaymentEvent
from numo9.tenancy.context import org_context
from tests.taxpayment_flow_helpers import ready

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(
        os.environ.get("NUMO9_CONCURRENCY_DB") != "1",
        reason="needs a dedicated throw-away test database (NUMO9_CONCURRENCY_DB=1)",
    ),
]

REQUESTS = 20


def test_twenty_parallel_pay_requests_create_exactly_one_payment() -> None:
    with freeze_time("2026-10-20 15:00:00", tick=True):
        ctx = ready()
    org, obl = ctx["org"], ctx["obl"]
    url = f"/api/v1/o/{org.public_id}/tax-payments/payments/"
    body = {"obligation": str(obl.public_id), "source_account": str(ctx["bank"].public_id)}
    clients = []
    for _ in range(REQUESTS):
        client = Client()
        client.force_login(ctx["owner"])
        clients.append(client)
    barrier = threading.Barrier(REQUESTS)
    results: list[tuple[int, str]] = []
    errors: list[BaseException] = []
    lock = threading.Lock()

    def pay(client: Client) -> None:
        try:
            barrier.wait(timeout=30)
            answer = client.post(url, body, "application/json")
            data: dict[str, Any] = answer.json()
            with lock:
                results.append((answer.status_code, data["payment"]["id"]))
        except BaseException as error:  # noqa: BLE001 - reported below
            with lock:
                errors.append(error)
        finally:
            connection.close()  # each thread's own connection

    threads = [threading.Thread(target=pay, args=(c,)) for c in clients]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=120)

    assert errors == []
    assert len(results) == REQUESTS
    statuses = sorted(code for code, _ in results)
    assert statuses.count(201) == 1 and statuses.count(200) == REQUESTS - 1
    assert len({payment for _, payment in results}) == 1  # everyone sees the same payment
    with org_context(org):
        assert TaxPayment.objects.filter(obligation=obl).count() == 1
        payment = TaxPayment.objects.get(obligation=obl)
        created = TaxPaymentEvent.objects.filter(payment=payment, from_status="")
        assert created.count() == 1
    assert payment.status == "submitted"  # sent once through the stub
