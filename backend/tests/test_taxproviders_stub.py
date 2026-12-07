"""P-06-T07 — StubTaxPaymentProvider: deterministic, controls (delay, forced outcome,
fail-on-nth), idempotency. Acceptance: the same key twice → the same ref."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from typing import Any

import pytest
from freezegun import freeze_time

from numo9.taxproviders.adapters.stub import StubTaxPaymentProvider
from numo9.taxproviders.interface import (
    IdempotencyConflict,
    ProviderUnavailable,
    UnknownReference,
)
from numo9.taxproviders.models import StubPayment, StubSettings
from numo9.taxproviders.registry import registry
from numo9.taxproviders.stub_engine import Controls, MemoryStore, StubEngine, reference
from numo9.tenancy.context import org_context
from tests.item_helpers import rls_flags
from tests.taxprovider_helpers import obligation, org, request

pytestmark = pytest.mark.django_db


@pytest.fixture
def a() -> Iterator[Any]:
    organisation = org()
    with org_context(organisation):
        yield organisation


def settings(organisation: Any, **values: Any) -> None:
    StubSettings.objects.update_or_create(organisation=organisation, defaults=values)


def test_registered_and_rls() -> None:
    assert isinstance(registry.get("stub"), StubTaxPaymentProvider)
    assert registry.entry("stub").sandbox  # type: ignore[union-attr]
    assert rls_flags("taxproviders_stubpayment") == (True, True)
    assert rls_flags("taxproviders_stubsettings") == (True, True)


def test_same_key_twice_returns_the_same_ref(a: Any) -> None:
    stub = StubTaxPaymentProvider()
    first = stub.initiate(request(a), "org:obl:123456:1")
    again = stub.initiate(request(a), "org:obl:123456:1")
    assert first.ref == again.ref == reference(str(a.public_id), "org:obl:123456:1")
    assert (first.status, first.raw_status, first.amount_cents) == ("submitted", "pending", 123456)
    assert StubPayment.objects.count() == 1
    other = stub.initiate(request(a), "org:obl:123456:2")
    assert other.ref != first.ref
    with pytest.raises(IdempotencyConflict):  # same key, another amount
        stub.initiate(request(a, amount_cents=100), "org:obl:123456:1")


def test_full_state_machine_with_delay(a: Any) -> None:
    settings(a, delay_seconds=300)
    stub = StubTaxPaymentProvider()
    with freeze_time("2026-10-20 15:00:00"):
        payment = stub.initiate(request(a), "k")
        assert stub.status(payment.ref).status == "submitted"
    with freeze_time("2026-10-20 15:04:59"):
        assert stub.status(payment.ref).status == "submitted"
    with freeze_time("2026-10-20 15:05:00"):
        done = stub.status(payment.ref)
    assert (done.status, done.raw_status, done.final) == ("confirmed", "accepted", True)
    assert done.confirmation_no and len(done.confirmation_no) == 10
    assert stub.status(payment.ref).confirmation_no == done.confirmation_no  # deterministic
    assert StubPayment.objects.get(ref=payment.ref).polls == 3
    refused = stub.cancel(payment.ref)
    assert (refused.cancelled, refused.status) == (False, "confirmed")
    assert "already accepted" in refused.reason


@pytest.mark.parametrize(
    ("outcome", "status", "raw"),
    [
        ("confirm", "confirmed", "accepted"),
        ("fail", "failed", "rejected"),
        ("pending", "submitted", "pending"),
        ("unknown", "needs_review", "on_hold_by_agency"),
    ],
)
def test_forced_outcomes(a: Any, outcome: str, status: str, raw: str) -> None:
    settings(a, forced_outcome=outcome)
    stub = StubTaxPaymentProvider()
    payment = stub.initiate(request(a), f"k-{outcome}")
    result = stub.status(payment.ref)
    assert (result.status, result.raw_status) == (status, raw)
    if outcome == "fail":
        assert result.failure_reason


def test_fail_on_nth_counts_new_payments_only(a: Any) -> None:
    settings(a, fail_on_nth=2)
    stub = StubTaxPaymentProvider()
    stub.initiate(request(a), "k1")
    stub.initiate(request(a), "k1")  # replay: not counted
    with pytest.raises(ProviderUnavailable) as error:
        stub.initiate(request(a), "k2")
    assert error.value.code == "taxproviders.stub.outage" and error.value.retryable
    assert stub.initiate(request(a), "k3").status == "submitted"


def test_cancel_before_final_and_refuse_control(a: Any) -> None:
    settings(a, forced_outcome="pending")
    stub = StubTaxPaymentProvider()
    payment = stub.initiate(request(a), "k")
    cancelled = stub.cancel(payment.ref)
    assert (cancelled.cancelled, cancelled.status) == (True, "cancelled")
    assert stub.status(payment.ref).status == "cancelled"
    settings(a, refuse_cancel=True)
    other = stub.initiate(request(a), "k2")
    refused = stub.cancel(other.ref)
    assert (refused.cancelled, refused.status) == (False, "submitted")


def test_quote_unknown_ref_and_no_organisation(a: Any) -> None:
    settings(a, fee_cents=150)
    stub = StubTaxPaymentProvider()
    quote = stub.quote(obligation(a))
    assert (quote.fee_cents, quote.total_cents) == (150, 123606)
    with pytest.raises(UnknownReference):
        stub.status("STUB-NOPE")
    with org_context(None), pytest.raises(ProviderUnavailable):
        stub.status("STUB-NOPE")


def test_memory_engine_is_deterministic() -> None:
    now = dt.datetime(2026, 10, 20, 15, tzinfo=dt.UTC)
    one, two = StubEngine(MemoryStore()), StubEngine(MemoryStore(Controls(delay_seconds=0)))
    r1 = one.initiate("org", "key", "h", 100, now)
    r2 = two.initiate("org", "key", "h", 100, now)
    assert r1.ref == r2.ref
    assert one.status(r1.ref, now).confirmation_no == two.status(r2.ref, now).confirmation_no
