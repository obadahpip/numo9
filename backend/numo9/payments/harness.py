"""Test-mode payment harness (P-01-T19): a fixture organisation connected to Stripe in **test
mode**, and Stripe's published test instruments, for the end-to-end checkout runs (P-01 settings,
P-02 pay page, P-04 PAD) on staging and in CI.

``seed(user_email=…)`` (``manage.py seed_payments_harness``) makes — once, idempotently — the
organisation "Numo9 Payments Harness Ltd." (Ontario, template chart, an operating chequing
account, an owner), connects it (``onboarding.connect``: a Stripe **test** Express account with
the test keys of staging, the tests' fake in CI) and returns what a run needs. It refuses to run
with live keys (``payments.harness.live``): the harness never touches real money.

Stripe test instruments (https://docs.stripe.com/testing — published test values, not secrets):
card 4242 4242 4242 4242 (any future expiry, any CVC, any postal code) succeeds; 4000 0000 0000
3220 asks for 3-D Secure; 4000 0000 0000 0002 is declined; Canadian PAD (ACSS debit) test account
transit 11000, institution 000, account 000123456789 succeeds, account 900123456789 fails.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction

from .config import current_mode
from .models import GatewayMode
from .onboarding import connect

HARNESS_ORG = "Numo9 Payments Harness Ltd."
TEST_CARDS: dict[str, str] = {
    "succeeds": "4242424242424242",
    "requires_3ds": "4000000000003220",
    "declined": "4000000000000002",
}
TEST_PAD: dict[str, dict[str, str]] = {
    "succeeds": {"transit": "11000", "institution": "000", "account": "000123456789"},
    "fails": {"transit": "11000", "institution": "000", "account": "900123456789"},
}


class LiveModeRefused(RuntimeError):
    """The harness runs in Stripe test mode only."""


def seed(user_email: str = "harness@numo9.test") -> dict[str, Any]:
    from numo9.accounts.models import User
    from numo9.banking.models import BankAccount
    from numo9.banking.services import create_bank_account
    from numo9.ledger.models import Account
    from numo9.ledger.template import load_template
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import Organisation, OrganisationMember

    if current_mode() != GatewayMode.TEST:
        raise LiveModeRefused("payments.harness.live")
    with transaction.atomic():
        org = Organisation.objects.filter(name=HARNESS_ORG).order_by("id").first()
        created = org is None
        if org is None:
            org = Organisation.objects.create(name=HARNESS_ORG)
        owner = User.objects.filter(email=user_email).first()
        if owner is None:
            owner = User.objects.create_user(user_email, name="Harness Owner")
        OrganisationMember.objects.get_or_create(
            organisation=org, user=owner, defaults={"role": "owner"}
        )
        with org_context(org):
            if not Account.objects.exists():
                load_template(org, "ON", actor=owner)
            if not BankAccount.objects.filter(type="chequing").exists():
                create_bank_account(
                    org, type="chequing", display_name="Operating chequing", user=owner
                )
    gateway = connect(org, owner)
    return {
        "organisation": str(org.public_id),
        "created": created,
        "owner": owner.email,
        "account": gateway.stripe_account_id,
        "mode": gateway.mode,
        "status": gateway.status,
        "test_cards": TEST_CARDS,
        "test_pad": TEST_PAD,
    }
