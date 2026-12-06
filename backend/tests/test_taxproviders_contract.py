"""P-06-T16 — the contract every tax-payment provider adapter must pass (parametrised): idempotency,
status transitions, cancel semantics, amount rounding, unknown references. Acceptance: the stub and
the bank-file provider pass (and the HTTP stub); the production adapter is reported
"not executed — no provider" until the Client chooses one (ADR-0017).

Each adapter has a *driver* that sets it up for an organisation and moves a payment to an outcome
the way its world does: the stub's control panel, the provider-stub's force endpoint, the
person's bank confirmation / rejection on the bank-file route.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import pytest
from django.test import override_settings
from freezegun import freeze_time

from numo9.taxproviders.adapters.bank_file import BankBillPaymentFileProvider
from numo9.taxproviders.adapters.stub import StubTaxPaymentProvider
from numo9.taxproviders.interface import (
    IdempotencyConflict,
    PaymentStatus,
    ProviderError,
    TaxPaymentProvider,
    UnknownReference,
    from_cents,
    to_cents,
)
from numo9.taxproviders.models import StubSettings
from numo9.taxproviders.registry import registry
from numo9.taxproviders.stubserver import serve
from numo9.tenancy.context import org_context
from tests.eft_helpers import originator
from tests.taxprovider_helpers import obligation, org, request, route

pytestmark = pytest.mark.django_db
TODAY = dt.date(2026, 10, 20)
STATUSES = {s.value for s in PaymentStatus}
SANDBOX = os.environ.get("NUMO9_TAXPAY_PROVIDER_SANDBOX_URL", "")


@dataclass
class Driver:
    provider: TaxPaymentProvider
    #: Move a payment to "confirm" / "fail" the way the adapter's world does.
    settle: Callable[[str, str], None]
    #: The status right after initiate.
    first_status: str


def _stub(a: Any) -> Driver:
    StubSettings.objects.update_or_create(organisation=a, defaults={"forced_outcome": "pending"})
    stub = StubTaxPaymentProvider()

    def settle(ref: str, outcome: str) -> None:
        stub.force(ref, outcome)

    return Driver(stub, settle, "submitted")


def _post(url: str, body: dict[str, Any]) -> None:
    """POST to the local provider-stub server started by the fixture (http only)."""
    data = json.dumps(body).encode()
    sent = urllib.request.Request(url, data, method="POST")  # noqa: S310 - local test server
    with urllib.request.urlopen(sent, timeout=5) as answer:  # noqa: S310 - local test server
        answer.read()


def _stub_http(a: Any, url: str) -> Driver:
    adapter = registry.get("stub_http")
    _post(f"{url}/v1/control", {"forced_outcome": "pending"})

    def settle(ref: str, outcome: str) -> None:
        _post(f"{url}/v1/payments/{ref}/force", {"outcome": outcome})

    return Driver(adapter, settle, "submitted")


def _bank_file(a: Any) -> Driver:
    route(a, "bank_file", bank_file_format="cpa005", bank_file_originator=originator(a))
    adapter = BankBillPaymentFileProvider()

    def settle(ref: str, outcome: str) -> None:
        if outcome == "confirm":
            adapter.confirm(ref, "BANK-REF-1")
        else:
            adapter.reject(ref, "Rejected by the bank")

    return Driver(adapter, settle, "initiated")


PROVIDERS = [
    "stub",
    "stub_http",
    "bank_file",
    pytest.param(
        "production",
        marks=pytest.mark.skipif(not SANDBOX, reason="not executed — no provider (ADR-0017)"),
    ),
]


@pytest.fixture(params=PROVIDERS)
def driver(request: pytest.FixtureRequest) -> Iterator[tuple[Any, Driver]]:
    key: str = request.param
    a = org()
    running = serve("127.0.0.1", 0) if key == "stub_http" else None
    url = f"http://127.0.0.1:{running.server_address[1]}" if running else ""
    with (
        freeze_time("2026-10-20 15:00:00", tick=True),
        override_settings(NUMO9_TAXPAY_STUB_URL=url, NUMO9_TAXPAY_ALLOW_UNCONFIRMED_PAYEES=True),
        org_context(a),
    ):
        if key == "stub":
            built = _stub(a)
        elif key == "stub_http":
            built = _stub_http(a, url)
        elif key == "bank_file":
            built = _bank_file(a)
        else:  # pragma: no cover - needs the provider's sandbox
            built = Driver(registry.get("production"), lambda ref, outcome: None, "submitted")
        yield a, built
    if running is not None:
        running.shutdown()
        running.server_close()


def payment_request(a: Any, amount_cents: int = 123456, **obligation_fields: Any) -> Any:
    return request(a, amount_cents=amount_cents, payment_date=TODAY, obligation=obligation_fields)


def test_idempotency_same_key_same_payment(driver: tuple[Any, Driver]) -> None:
    a, d = driver
    first = d.provider.initiate(payment_request(a), "org:obl-1:123456:1")
    again = d.provider.initiate(payment_request(a), "org:obl-1:123456:1")
    assert first.ref == again.ref and first.provider_key == d.provider.key
    other = d.provider.initiate(payment_request(a), "org:obl-1:123456:2")
    assert other.ref != first.ref
    with pytest.raises(IdempotencyConflict):
        d.provider.initiate(payment_request(a, amount_cents=100), "org:obl-1:123456:1")


def test_status_transitions_to_confirmed_and_failed(driver: tuple[Any, Driver]) -> None:
    a, d = driver
    one = d.provider.initiate(payment_request(a), "k-confirm")
    assert one.status == d.first_status and one.status in STATUSES
    assert d.provider.status(one.ref).status == d.first_status
    d.settle(one.ref, "confirm")
    confirmed = d.provider.status(one.ref)
    assert (confirmed.status, confirmed.final) == ("confirmed", True)
    assert confirmed.confirmation_no
    two = d.provider.initiate(payment_request(a), "k-fail")
    d.settle(two.ref, "fail")
    failed = d.provider.status(two.ref)
    assert (failed.status, failed.final) == ("failed", True)
    assert failed.failure_reason
    # a final status never changes back
    assert d.provider.status(one.ref).status == "confirmed"


def test_cancel_semantics(driver: tuple[Any, Driver]) -> None:
    a, d = driver
    fresh = d.provider.initiate(payment_request(a), "k-cancel")
    result = d.provider.cancel(fresh.ref)
    if fresh.status == "initiated" or d.provider.supports_cancel_after_submit:
        assert (result.cancelled, result.status) == (True, "cancelled")
        assert d.provider.status(fresh.ref).status == "cancelled"
    else:
        assert not result.cancelled and result.reason
    done = d.provider.initiate(payment_request(a), "k-cancel-done")
    d.settle(done.ref, "confirm")
    refused = d.provider.cancel(done.ref)
    assert (refused.cancelled, refused.status) == (False, "confirmed") and refused.reason


@pytest.mark.parametrize("cents", [1, 99, 123456, 9_999_999_999])
def test_amounts_cross_exactly_in_cents(driver: tuple[Any, Driver], cents: int) -> None:
    a, d = driver
    payment = d.provider.initiate(payment_request(a, amount_cents=cents), f"k-{cents}")
    assert payment.amount_cents == cents
    assert to_cents(from_cents(cents)) == cents
    quote = d.provider.quote(obligation(a, amount_cents=cents))
    assert quote.amount_cents == cents and quote.total_cents == cents + quote.fee_cents


def test_unknown_reference(driver: tuple[Any, Driver]) -> None:
    _a, d = driver
    with pytest.raises((UnknownReference, ProviderError)):
        d.provider.status("NO-SUCH-REF")
