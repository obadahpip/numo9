"""P-01-T05 — Secrets and configuration of online payments. Acceptance: gitleaks clean; keys never
logged (security test).

Covers: the settings default to "off" (no Connect webhook secret, no application fee, live keys
not allowed outside production; production settings allow them); a live key outside production is
refused at run time (no gateway, ``payments.live_key_refused`` logged without the key) and by the
system check ``payments.E001``; a Connect webhook secret that isn't ``whsec_…`` fails
``payments.E002``; the mode follows the key; an account connected in test mode is refused under a
live key (409 ``payments.mode_mismatch``); a Standard account's own key is stored encrypted (the
column holds ``n9e1:…``, never the key), validated (shape, mode) and never appears in logs (the
scrubber redacts it) nor in the audit-safe ``repr``; ``rotate_payment_keys`` reads the key from
stdin, verifies it opens the same account, stores it, prints only the masked account; the
application fee is 0 by default; the secrets template names the Connect webhook secret; the
gitleaks Stripe rules find no secret in the payments sources, tests and fixtures.
"""

from __future__ import annotations

import io
import logging
import re
import tomllib
from pathlib import Path

import pytest
import responses
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import override_settings

from numo9.i18n.errors import CatalogueError
from numo9.payments import config
from numo9.payments.errors import PaymentsUnavailable
from numo9.payments.gateway import get_gateway
from numo9.payments.models import PaymentGatewayAccount
from numo9.payments.onboarding import refresh
from numo9.security.scrubbing import ScrubbingFilter
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db
ROOT = Path(__file__).resolve().parents[2]
TEST_KEY = "sk_test_" + "a1B2" * 6
LIVE_KEY = "sk_live_" + "c3D4" * 6
OWN_KEY = "rk_test_" + "e5F6" * 6


def test_settings_default_to_off() -> None:
    assert settings.STRIPE_CONNECT_WEBHOOK_SECRET == ""
    assert settings.NUMO9_CONNECT_GATEWAY == ""
    assert settings.NUMO9_STRIPE_LIVE_ALLOWED is False
    assert settings.NUMO9_CONNECT_APPLICATION_FEE_BPS == 0
    prod = (ROOT / "backend" / "numo9" / "settings" / "prod.py").read_text()
    assert "NUMO9_STRIPE_LIVE_ALLOWED = True" in prod


def test_a_live_key_is_refused_outside_production(caplog: pytest.LogCaptureFixture) -> None:
    with override_settings(STRIPE_SECRET_KEY=LIVE_KEY, NUMO9_CONNECT_GATEWAY=""):
        with caplog.at_level(logging.WARNING, logger="numo9.payments"):
            assert config.secret_key() == ""
        with pytest.raises(PaymentsUnavailable):
            get_gateway()
        ids = [problem.id for problem in config.check_stripe_keys()]
        assert ids == ["payments.E001"]
    assert "payments.live_key_refused" in caplog.text and LIVE_KEY not in caplog.text
    with override_settings(STRIPE_SECRET_KEY=LIVE_KEY, NUMO9_STRIPE_LIVE_ALLOWED=True):
        assert config.secret_key() == LIVE_KEY and config.current_mode() == "live"
        assert config.check_stripe_keys() == []
    with override_settings(STRIPE_SECRET_KEY=TEST_KEY):
        assert config.current_mode() == "test" and config.check_stripe_keys() == []


def test_connect_webhook_secret_shape() -> None:
    with override_settings(STRIPE_CONNECT_WEBHOOK_SECRET="not-a-secret"):  # noqa: S106
        assert [p.id for p in config.check_stripe_keys()] == ["payments.E002"]
    with override_settings(STRIPE_CONNECT_WEBHOOK_SECRET="whsec_" + "z" * 24):
        assert config.check_stripe_keys() == []


def test_a_test_mode_account_is_refused_under_a_live_key() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    row = PaymentGatewayAccount.objects.create(
        organisation=org, stripe_account_id="acct_1QmapleTEST0001", mode="test"
    )
    with (
        override_settings(STRIPE_SECRET_KEY=LIVE_KEY, NUMO9_STRIPE_LIVE_ALLOWED=True),
        pytest.raises(CatalogueError) as refused,
    ):
        refresh(row)
    assert refused.value.status_code == 409 and refused.value.get_codes() == (
        "payments.mode_mismatch"
    )


def test_an_own_key_is_encrypted_validated_and_never_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    row = PaymentGatewayAccount.objects.create(
        organisation=org, stripe_account_id="acct_1QstdTEST00002", topology="standard"
    )
    for bad in ("pk_test_" + "x" * 24, LIVE_KEY, "sk_test_short"):
        with pytest.raises(CatalogueError) as refused:
            config.store_account_key(row, bad)
        assert refused.value.get_codes() == "payments.key_invalid"
    with caplog.at_level(logging.DEBUG, logger="numo9.payments"):
        config.store_account_key(row, OWN_KEY)
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT secret_key FROM payments_paymentgatewayaccount WHERE id=%s", [row.pk]
        )
        stored = cursor.fetchone()[0]
    assert stored.startswith("n9e1:") and OWN_KEY not in stored
    assert PaymentGatewayAccount.objects.get(pk=row.pk).secret_key == OWN_KEY
    assert OWN_KEY not in caplog.text
    # a key that slips into a log message is redacted by the logging scrubber
    record = logging.LogRecord("numo9.payments", logging.ERROR, "", 0, f"key {OWN_KEY}", (), None)
    ScrubbingFilter().filter(record)
    assert OWN_KEY not in record.getMessage()


def test_rotate_payment_keys_verifies_with_stripe_and_masks_output() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    row = PaymentGatewayAccount.objects.create(
        organisation=org, stripe_account_id="acct_1QstdTEST00002", topology="standard"
    )
    out = io.StringIO()
    with (
        override_settings(
            STRIPE_SECRET_KEY=TEST_KEY, STRIPE_API_BASE="", NUMO9_STRIPE_NETWORK_RETRIES=0
        ),
        responses.RequestsMock(assert_all_requests_are_fired=False) as mock,
    ):
        mock.get(
            "https://api.stripe.com/v1/account",
            json={"id": "acct_1QstdTEST00002", "object": "account"},
        )
        call_command(
            "rotate_payment_keys",
            gateway=str(row.public_id),
            stdin=io.StringIO(OWN_KEY + "\n"),
            stdout=out,
        )
        assert mock.calls[0].request.headers["Authorization"] == f"Bearer {OWN_KEY}"
        mock.replace(
            responses.GET,
            "https://api.stripe.com/v1/account",
            json={"id": "acct_1Qsomeoneelse001", "object": "account"},
        )
        with pytest.raises(CommandError, match="another Stripe account"):
            call_command(
                "rotate_payment_keys",
                gateway=str(row.public_id),
                stdin=io.StringIO("rk_test_" + "g7H8" * 6 + "\n"),
            )
    assert "key replaced for acct_…0002" in out.getvalue() and OWN_KEY not in out.getvalue()
    assert PaymentGatewayAccount.objects.get(pk=row.pk).secret_key == OWN_KEY
    with pytest.raises(CommandError, match="isn't a Stripe secret"):
        call_command("rotate_payment_keys", gateway=str(row.public_id), stdin=io.StringIO("\n"))
    listing = io.StringIO()
    call_command("rotate_payment_keys", list=True, stdout=listing)
    assert "1 account(s) hold their own key" in listing.getvalue()
    assert OWN_KEY not in listing.getvalue()


def test_application_fee_is_zero_by_default() -> None:
    assert config.application_fee(101_700) == 0
    with override_settings(NUMO9_CONNECT_APPLICATION_FEE_BPS=50):
        assert config.application_fee(101_700) == 509  # 0.50 %, rounded half up


def test_the_secrets_template_names_the_connect_secret() -> None:
    template = (ROOT / "infra" / "secrets" / "env.template").read_text()
    assert re.search(r"^STRIPE_CONNECT_WEBHOOK_SECRET=$", template, re.M)


def test_gitleaks_stripe_rules_find_nothing_in_payments_files() -> None:
    rules = {r["id"]: r for r in tomllib.loads((ROOT / ".gitleaks.toml").read_text())["rules"]}
    patterns = [
        re.compile(rules[rule]["regex"])
        for rule in ("numo9-stripe-secret-key", "numo9-stripe-webhook-secret")
    ]
    backend = ROOT / "backend"
    files = [
        *sorted((backend / "numo9" / "payments").rglob("*.py")),
        *sorted((backend / "tests").glob("*payments*.py")),
        *sorted((backend / "tests" / "fixtures" / "stripe_connect").glob("*")),
    ]
    assert files
    found = [
        str(path.relative_to(ROOT))
        for path in files
        if any(p.search(path.read_text(errors="ignore")) for p in patterns)
    ]
    assert found == []
