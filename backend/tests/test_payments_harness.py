"""P-01-T19 — the test-mode payments harness (backend part): the fixture organisation connected in
test mode, Stripe's test instruments, idempotent, never with live keys. The browser part is the
Playwright harness (frontend/e2e/payments-harness.ts + the payments-*.spec.ts runs)."""

from __future__ import annotations

import io
import json
from collections.abc import Iterator

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from numo9.payments.harness import TEST_CARDS, TEST_PAD
from numo9.payments.models import PaymentGatewayAccount
from numo9.tenancy.models import Organisation
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def test_seed_is_idempotent_and_in_test_mode() -> None:
    out = io.StringIO()
    call_command("seed_payments_harness", json=True, stdout=out)
    first = json.loads(out.getvalue())
    assert first["created"] is True and first["mode"] == "test"
    assert first["account"].startswith("acct_") and first["owner"] == "harness@numo9.test"
    assert first["test_cards"]["succeeds"] == "4242424242424242"
    out = io.StringIO()
    call_command("seed_payments_harness", stdout=out)
    assert out.getvalue().startswith("found organisation")
    assert Organisation.objects.filter(name="Numo9 Payments Harness Ltd.").count() == 1
    gateway = PaymentGatewayAccount.objects.get(organisation__name="Numo9 Payments Harness Ltd.")
    assert gateway.clearing_account is not None and gateway.payout_account is not None
    assert [n for n, _p in FakeConnectGateway.calls].count("create_account") == 1


def test_live_keys_are_refused() -> None:
    with (
        override_settings(STRIPE_SECRET_KEY="sk_live_" + "z" * 24, NUMO9_STRIPE_LIVE_ALLOWED=True),
        pytest.raises(CommandError, match="test mode only"),
    ):
        call_command("seed_payments_harness", stdout=io.StringIO())


def test_stripe_test_instruments() -> None:
    assert set(TEST_CARDS) == {"succeeds", "requires_3ds", "declined"}
    assert TEST_PAD["succeeds"] == {
        "transit": "11000",
        "institution": "000",
        "account": "000123456789",
    }
