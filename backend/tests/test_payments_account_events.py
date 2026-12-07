"""P-01-T07 — ``account.updated`` / ``capability.updated`` handlers. Acceptance: a restricted
account → banner + email.

Covers: an ``account.updated`` event (recorded-shape account objects) refreshes the gateway's
flags, requirements, capabilities and status (onboarding → active → restricted); becoming
restricted tells the organisation's owner and admins once — an email (the A-07 email channel, in
the outbox) and an in-app notification naming Stripe's requirements in plain language and linking
to Settings ▸ Payments — and the banner says what is paused, what is needed and by when; a second
restricted event doesn't tell them again; active again resets it; an older event delivered late
doesn't overwrite a newer state; ``capability.updated`` stores the capability's status; the
plain-language sentences (dob day / month / year → one sentence, person tokens, unknown codes
still a sentence).
"""

from __future__ import annotations

from typing import Any

import pytest

from numo9.accounts.models import User
from numo9.notifications.models import EmailMessage, Notification
from numo9.payments.events import record_event
from numo9.payments.models import PaymentGatewayAccount
from numo9.payments.presentation import banner_for, requirement_sentences
from numo9.payments.processing import process_event
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.payments_helpers import connect_event, fixture

pytestmark = pytest.mark.django_db
ACCOUNT = "acct_1QmapleTEST0001"
KIND = "notifications.payments.restricted"


def emails(org: Any) -> list[str]:
    """The A-07 emails queued for the organisation (sent by the email task; Mailpit in dev)."""
    with org_context(org):
        return sorted(EmailMessage.objects.filter(kind=KIND).values_list("to_email", flat=True))


@pytest.fixture
def org() -> Organisation:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    for email, role in (
        ("olivia@maple.ca", "owner"),
        ("adam@maple.ca", "admin"),
        ("sam@maple.ca", "sales"),
    ):
        user = User.objects.create_user(email, password="x" * 12, name=email.split("@")[0])
        OrganisationMember.objects.create(organisation=org, user=user, role=role)
    return org


@pytest.fixture
def gateway(org: Organisation) -> PaymentGatewayAccount:
    return PaymentGatewayAccount.objects.create(organisation=org, stripe_account_id=ACCOUNT)


def deliver(event_type: str, obj: dict[str, Any], capture: Any, created: int = 0) -> str:
    row, _ = record_event(connect_event(event_type, obj, created=created or None))
    with capture(execute=True):
        return process_event(row.pk)


def test_account_updates_refresh_the_gateway(
    gateway: PaymentGatewayAccount, django_capture_on_commit_callbacks: Any
) -> None:
    deliver("account.updated", fixture("account_new"), django_capture_on_commit_callbacks, 100)
    gateway.refresh_from_db()
    assert gateway.status == "onboarding" and "external_account" in gateway.currently_due
    banner = banner_for(gateway)
    assert banner is not None and banner["level"] == "info"
    assert "A bank account for payouts" in banner["items"]
    assert "Business representative's date of birth" in banner["items"]
    deliver("account.updated", fixture("account_active"), django_capture_on_commit_callbacks, 200)
    gateway.refresh_from_db()
    assert gateway.status == "active" and gateway.charges_enabled and gateway.payouts_enabled
    assert gateway.capabilities["acss_debit_payments"] == "active"
    assert banner_for(gateway) is None and emails(gateway.organisation) == []


def test_a_restricted_account_gets_a_banner_and_an_email_once(
    org: Organisation, gateway: PaymentGatewayAccount, django_capture_on_commit_callbacks: Any
) -> None:
    deliver("account.updated", fixture("account_active"), django_capture_on_commit_callbacks, 100)
    deliver(
        "account.updated", fixture("account_restricted"), django_capture_on_commit_callbacks, 200
    )
    gateway.refresh_from_db()
    assert gateway.status == "restricted" and gateway.restricted_notified_at is not None
    banner = banner_for(gateway)
    assert banner is not None
    assert banner["level"] == "warning" and banner["action"] == "finish_setup"
    assert banner["title"] == "Stripe has paused payouts until it gets more information."
    assert banner["items"] == ["A bank account for payouts"]
    assert banner["deadline"] == "2026-12-20T00:00:00+00:00"
    assert emails(org) == ["adam@maple.ca", "olivia@maple.ca"]  # owner and admin, not sales
    with org_context(org):
        body = EmailMessage.objects.filter(kind=KIND).first().text_body  # type: ignore[union-attr]
        assert Notification.objects.filter(title_key=KIND).count() == 2
    assert "acct_…0001" in body and "A bank account for payouts" in body
    assert f"/o/{org.public_id}/settings/payments" in body
    # still restricted: nobody is told again
    deliver(
        "account.updated", fixture("account_restricted"), django_capture_on_commit_callbacks, 300
    )
    assert len(emails(org)) == 2
    # fixed, then restricted again: told again
    deliver("account.updated", fixture("account_active"), django_capture_on_commit_callbacks, 400)
    gateway.refresh_from_db()
    assert gateway.restricted_notified_at is None
    deliver(
        "account.updated", fixture("account_restricted"), django_capture_on_commit_callbacks, 500
    )
    assert len(emails(org)) == 4


def test_an_older_event_does_not_overwrite_a_newer_state(
    gateway: PaymentGatewayAccount, django_capture_on_commit_callbacks: Any
) -> None:
    deliver("account.updated", fixture("account_active"), django_capture_on_commit_callbacks, 500)
    deliver("account.updated", fixture("account_new"), django_capture_on_commit_callbacks, 400)
    gateway.refresh_from_db()
    assert gateway.status == "active"


def test_capability_updates(
    gateway: PaymentGatewayAccount, django_capture_on_commit_callbacks: Any
) -> None:
    capability = {
        "id": "acss_debit_payments",
        "object": "capability",
        "account": ACCOUNT,
        "requested": True,
        "status": "pending",
    }
    assert deliver("capability.updated", capability, django_capture_on_commit_callbacks) == (
        "processed"
    )
    gateway.refresh_from_db()
    assert gateway.capabilities == {"acss_debit_payments": "pending"}


def test_events_of_a_disconnected_account_change_nothing(
    gateway: PaymentGatewayAccount, django_capture_on_commit_callbacks: Any
) -> None:
    from django.utils import timezone

    gateway.disconnected_at = timezone.now()
    gateway.status = "disconnected"
    gateway.save()
    deliver("account.updated", fixture("account_active"), django_capture_on_commit_callbacks)
    gateway.refresh_from_db()
    assert gateway.status == "disconnected" and not gateway.charges_enabled


def test_plain_language_requirements() -> None:
    assert requirement_sentences(
        [
            "individual.dob.day",
            "individual.dob.month",
            "individual.dob.year",
            "person_1AbCdE.dob.day",
            "company.tax_id",
            "tos_acceptance.date",
            "business_profile.url",
            "something.new",
        ]
    ) == [
        "Business representative's date of birth",
        "Your business number (BN)",
        "Accept Stripe's services agreement",
        "Your business website, or a description of what you sell",
        "Other information Stripe asked for (something.new)",
    ]
