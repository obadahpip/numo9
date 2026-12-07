"""P-06-T13 — the status poller job (every 5 min for submitted payments, backoff to 1 h after
24 h, stop at final). Acceptance: the poller moves a stub payment to confirmed."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from typing import Any

import pytest
from django.conf import settings
from freezegun import freeze_time

from numo9.taxproviders import service
from numo9.taxproviders.adapters.stub import StubTaxPaymentProvider
from numo9.taxproviders.models import ProviderCall, StubSettings, TrackedPayment
from numo9.taxproviders.poller import JOB, poll_due
from numo9.taxproviders.service import STATUS_LISTENERS, StatusChange, next_poll_after
from numo9.taxproviders.tasks import poll_job
from numo9.tenancy.context import org_context
from tests.item_helpers import rls_flags
from tests.taxprovider_helpers import org, request

pytestmark = pytest.mark.django_db
UTC = dt.UTC


@pytest.fixture
def changes() -> Iterator[list[StatusChange]]:
    seen: list[StatusChange] = []
    STATUS_LISTENERS.append(seen.append)
    yield seen
    STATUS_LISTENERS.remove(seen.append)


def stub_org(**controls: Any) -> Any:
    a = org()
    with org_context(a):
        StubSettings.objects.update_or_create(organisation=a, defaults=controls)
    return a


def tracked(a: Any, ref: str) -> TrackedPayment:
    with org_context(a):
        found: TrackedPayment = TrackedPayment.objects.get(ref=ref)
        return found


def test_beat_entry_rls_and_backoff_rule() -> None:
    entry = settings.CELERY_BEAT_SCHEDULE[JOB]
    assert entry["task"] == "numo9.taxproviders.poll" == poll_job.name
    assert str(entry["schedule"]._orig_minute) == "*/5"
    assert rls_flags("taxproviders_trackedpayment") == (True, True)
    t0 = dt.datetime(2026, 10, 20, 15, tzinfo=UTC)
    assert next_poll_after(t0, t0 + dt.timedelta(hours=1), "submitted") == t0 + dt.timedelta(
        hours=1, minutes=5
    )
    later = t0 + dt.timedelta(hours=24)
    assert next_poll_after(t0, later, "submitted") == later + dt.timedelta(hours=1)
    assert next_poll_after(t0, later, "confirmed") is None


def test_poller_moves_stub_payment_to_confirmed(changes: list[StatusChange]) -> None:
    a = stub_org(delay_seconds=600)
    with freeze_time("2026-10-20 15:00:00"):
        payment, row = service.initiate(a, StubTaxPaymentProvider(), request(a), "k1")
        assert (payment.status, row.next_poll_at) == (
            "submitted",
            dt.datetime(2026, 10, 20, 15, 5, tzinfo=UTC),
        )
        assert poll_due()["checked"] == 0  # nothing due yet
    with freeze_time("2026-10-20 15:05:00"):
        assert poll_due() == {"checked": 1, "changed": 0, "errors": 0}  # still pending (delay)
    with freeze_time("2026-10-20 15:10:00"):
        assert poll_due() == {"checked": 1, "changed": 1, "errors": 0}
    row = tracked(a, payment.ref)
    assert (row.status, row.next_poll_at, row.polls) == ("confirmed", None, 2)
    assert row.confirmation_no and row.final_at is not None
    assert [(c.previous, c.status, c.source) for c in changes] == [
        ("submitted", "confirmed", "poll")
    ]
    with freeze_time("2026-10-21 15:10:00"):
        assert poll_due()["checked"] == 0  # stops at final
    with org_context(a):
        assert ProviderCall.objects.filter(operation="status").count() == 2


def test_backoff_to_hourly_after_24_hours() -> None:
    a = stub_org(forced_outcome="pending")
    with freeze_time("2026-10-20 15:00:00"):
        payment, _row = service.initiate(a, StubTaxPaymentProvider(), request(a), "k")
    with freeze_time("2026-10-21 15:30:00"):  # 24 h 30 min later
        poll_due()
    row = tracked(a, payment.ref)
    assert row.status == "submitted"
    assert row.next_poll_at == dt.datetime(2026, 10, 21, 16, 30, tzinfo=UTC)
    with freeze_time("2026-10-21 16:00:00"):
        assert poll_due()["checked"] == 0
    with freeze_time("2026-10-21 16:30:00"):
        assert poll_due()["checked"] == 1


def test_provider_error_on_one_payment_does_not_stop_the_others() -> None:
    a = stub_org(delay_seconds=0)
    b = stub_org()
    with freeze_time("2026-10-20 15:00:00"):
        broken, _ = service.initiate(a, StubTaxPaymentProvider(), request(a), "ka")
        fine, _ = service.initiate(b, StubTaxPaymentProvider(), request(b), "kb")
    with org_context(a):  # the stub forgets the payment: status answers "unknown reference"
        from numo9.taxproviders.models import StubPayment

        StubPayment.objects.filter(ref=broken.ref).update(ref="STUB-GONE")
    with freeze_time("2026-10-20 15:05:00"):
        assert poll_due() == {"checked": 2, "changed": 1, "errors": 1}
    assert tracked(b, fine.ref).status == "confirmed"
    gone = tracked(a, broken.ref)
    assert gone.status == "submitted"
    assert gone.next_poll_at == dt.datetime(2026, 10, 20, 15, 10, tzinfo=UTC)


def test_initiate_replay_is_one_tracked_payment(changes: list[StatusChange]) -> None:
    a = stub_org()
    first, _ = service.initiate(a, StubTaxPaymentProvider(), request(a), "same")
    again, _ = service.initiate(a, StubTaxPaymentProvider(), request(a), "same")
    assert first.ref == again.ref
    with org_context(a):
        assert TrackedPayment.objects.count() == 1
        assert ProviderCall.objects.filter(operation="initiate").count() == 2
    cancelled = service.cancel(a, "stub", first.ref)  # not polled yet: still pending at the stub
    assert cancelled.cancelled
    assert (tracked(a, first.ref).status, tracked(a, first.ref).next_poll_at) == ("cancelled", None)
    assert [(c.previous, c.status, c.source) for c in changes] == [
        ("submitted", "cancelled", "action")
    ]
