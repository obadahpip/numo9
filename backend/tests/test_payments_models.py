"""P-01-T03 — ``PaymentGatewayAccount``. Acceptance: one active account per owner, enforced by the
database (migration test).

Covers: the migration is applied; defaults (Express, test mode, onboarding, cards + wallets);
exactly one owner (organisation xor practice); a second active account for the same organisation
or practice is refused by the database while the first is connected and allowed once it is
disconnected; a Stripe account id is used by one active row only and must look like ``acct_…``;
status, mode and topology values; the disconnected status goes with ``disconnected_at``; the
status Stripe's fields mean (``derive_status``); the masked account id; the platform allow-list.
"""

from __future__ import annotations

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone

from numo9.payments.models import (
    GatewayStatus,
    PaymentGatewayAccount,
    derive_status,
)
from numo9.tenancy.checks import PLATFORM_MODELS
from numo9.tenancy.models import Organisation, Practice

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def practice() -> Practice:
    return Practice.objects.create(name="Lakeshore CPA")


def refused(**fields: object) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        PaymentGatewayAccount.objects.create(**fields)


def test_the_migration_is_applied() -> None:
    executor = MigrationExecutor(connection)
    assert ("payments", "0001_payment_gateway_account") in executor.loader.applied_migrations


def test_defaults(org: Organisation) -> None:
    account = PaymentGatewayAccount.objects.create(organisation=org)
    assert (account.provider, account.topology, account.mode, account.status) == (
        "stripe",
        "express",
        "test",
        "onboarding",
    )
    assert account.methods_enabled == ["card", "wallets"]
    assert account.requirements == {} and account.capabilities == {}
    assert (account.country, account.default_currency) == ("CA", "CAD")
    assert not (account.charges_enabled or account.payouts_enabled or account.details_submitted)
    assert account.owner == org and account.owner_kind == "organisation" and account.is_active


def test_exactly_one_owner(org: Organisation, practice: Practice) -> None:
    refused()
    refused(organisation=org, practice=practice)
    made = PaymentGatewayAccount.objects.create(practice=practice)
    assert made.owner == practice and made.owner_kind == "practice"


def test_one_active_account_per_organisation(org: Organisation) -> None:
    first = PaymentGatewayAccount.objects.create(organisation=org, stripe_account_id="acct_1A")
    refused(organisation=org, stripe_account_id="acct_1B")
    refused(organisation=org)
    first.disconnected_at = timezone.now()
    first.status = GatewayStatus.DISCONNECTED
    first.save()
    second = PaymentGatewayAccount.objects.create(organisation=org, stripe_account_id="acct_1B")
    assert second.is_active
    assert PaymentGatewayAccount.objects.filter(organisation=org).count() == 2
    other = Organisation.objects.create(name="Birch Lane Bakery Ltd.")
    PaymentGatewayAccount.objects.create(organisation=other)  # another owner is not affected


def test_one_active_account_per_practice(practice: Practice) -> None:
    PaymentGatewayAccount.objects.create(practice=practice)
    refused(practice=practice)


def test_a_stripe_account_is_used_by_one_active_row(org: Organisation) -> None:
    PaymentGatewayAccount.objects.create(organisation=org, stripe_account_id="acct_SAME")
    other = Organisation.objects.create(name="Birch Lane Bakery Ltd.")
    refused(organisation=other, stripe_account_id="acct_SAME")
    refused(organisation=other, stripe_account_id="cus_123")


@pytest.mark.parametrize(
    "fields",
    [
        {"mode": "prod"},
        {"status": "pending"},
        {"topology": "custom"},
        {"status": GatewayStatus.DISCONNECTED},  # without disconnected_at
        {"disconnected_at": timezone.now()},  # without the disconnected status
    ],
)
def test_values_are_checked(org: Organisation, fields: dict[str, object]) -> None:
    refused(organisation=org, **fields)


@pytest.mark.parametrize(
    ("fields", "status"),
    [
        ({}, "onboarding"),
        (
            {
                "details_submitted": True,
                "requirements": {"disabled_reason": "requirements.pending_verification"},
            },
            "onboarding",
        ),
        ({"details_submitted": True, "charges_enabled": True, "payouts_enabled": True}, "active"),
        (
            {
                "details_submitted": True,
                "charges_enabled": True,
                "payouts_enabled": True,
                "requirements": {"currently_due": ["external_account"]},
            },
            "active",
        ),
        (
            {
                "details_submitted": True,
                "charges_enabled": True,
                "payouts_enabled": False,
                "requirements": {"past_due": ["external_account"]},
            },
            "restricted",
        ),
        (
            {
                "details_submitted": True,
                "requirements": {"disabled_reason": "requirements.past_due"},
            },
            "restricted",
        ),
        ({"requirements": {"disabled_reason": "rejected.fraud"}}, "rejected"),
    ],
)
def test_derive_status(org: Organisation, fields: dict[str, object], status: str) -> None:
    account = PaymentGatewayAccount(organisation=org, **fields)
    assert derive_status(account) == status


def test_masked_account_and_requirements(org: Organisation) -> None:
    account = PaymentGatewayAccount(
        organisation=org,
        stripe_account_id="acct_1QwErTy8XYZ",
        requirements={"currently_due": ["individual.dob.day"], "past_due": ["external_account"]},
    )
    assert account.masked_account == "acct_…8XYZ"
    assert account.currently_due == ["individual.dob.day"]
    assert account.past_due == ["external_account"]


def test_it_is_an_allow_listed_platform_model() -> None:
    assert "payments.PaymentGatewayAccount" in PLATFORM_MODELS
