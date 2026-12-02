"""J-03-T05 — concurrent pulls: the entries' rows are locked during a pull (SELECT … FOR
UPDATE), so two people pulling the same approved time into two invoices at the same time are
serialised — one adds it, the other gets "already billed" and nothing of theirs is written; the
partial unique index on active links refuses a duplicate even past the service (fallback)."""

from __future__ import annotations

import threading
import time
from typing import Any

import pytest
from django.db import connection

from numo9.tenancy.context import org_context
from numo9.timesheets import billing
from numo9.timesheets.billing import BillingRefused, PullResult, pull
from numo9.timesheets.models import BillableLink, BillableLinkStatus, TimeEntryStatus
from tests.billable_helpers import approved_time, billing_books, draft_invoice

HOLD = 0.5


@pytest.mark.django_db(transaction=True)
def test_two_simultaneous_pulls_one_gets_already_billed(monkeypatch: pytest.MonkeyPatch) -> None:
    books = billing_books("Race Interiors Inc.")
    entry = approved_time(books["alex"], books["reno"], 120)
    other = approved_time(books["jo"], books["reno"], 60)
    invoices = {"alice": draft_invoice(books), "bob": draft_invoice(books)}
    keys = [f"time:{entry.public_id}", f"time:{other.public_id}"]
    checked = billing._refuse_unbillable

    def hold_after_lock(items: Any, invoice: Any) -> None:
        checked(items, invoice)
        time.sleep(HOLD)  # keep the rows locked while the other pull arrives

    monkeypatch.setattr(billing, "_refuse_unbillable", hold_after_lock)
    barrier = threading.Barrier(2)
    results: dict[str, Any] = {}
    took: dict[str, float] = {}

    def person(name: str) -> None:
        try:
            barrier.wait(timeout=30)
            started = time.monotonic()
            try:
                results[name] = pull(invoices[name], keys, user=books["owner"])
            finally:
                took[name] = time.monotonic() - started
        except BaseException as error:  # noqa: BLE001 — asserted below
            results[name] = error
        finally:
            connection.close()

    threads = [threading.Thread(target=person, args=(name,)) for name in invoices]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    won = [name for name, result in results.items() if isinstance(result, PullResult)]
    lost = [name for name, result in results.items() if isinstance(result, BillingRefused)]
    assert len(won) == 1 and len(lost) == 1, results
    refusal = results[lost[0]]
    assert refusal.code == "billable.already_billed"
    assert set(refusal.params["items"]) == set(keys)
    # The loser waited on the lock (the winner held it), then read the entries as billed.
    assert took[lost[0]] >= HOLD
    with org_context(books["org"]):
        active = BillableLink.objects.filter(status=BillableLinkStatus.ACTIVE)
        assert active.count() == 2
        assert {link.invoice_id for link in active} == {invoices[won[0]].pk}
        loser = invoices[lost[0]]
        loser.refresh_from_db()
        assert loser.lines.count() == 1  # only its typed line: nothing of the losing pull
        entry.refresh_from_db()
        assert entry.status == TimeEntryStatus.BILLED


@pytest.mark.django_db
def test_the_unique_index_backs_the_service_up(monkeypatch: pytest.MonkeyPatch) -> None:
    """Even if the checks were bypassed, the second active link is refused at the database and
    reported as already billed — the pull is rolled back whole."""
    books = billing_books()
    entry = approved_time(books["alex"], books["reno"], 60)
    pull(draft_invoice(books), [f"time:{entry.public_id}"])
    monkeypatch.setattr(billing, "_billed_elsewhere", lambda items: [])
    monkeypatch.setattr(
        billing,
        "_refuse_unbillable",
        lambda items, invoice: None,
    )
    second = draft_invoice(books)
    with pytest.raises(BillingRefused) as refused:
        pull(second, [f"time:{entry.public_id}"])
    assert refused.value.code == "billable.already_billed"
    with org_context(books["org"]):
        second.refresh_from_db()
        assert second.lines.count() == 1
        assert BillableLink.objects.filter(invoice=second).count() == 0
