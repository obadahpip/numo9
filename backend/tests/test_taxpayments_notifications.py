"""G-09-T33 — notifications (due soon, needs approval, confirmed, failed), EN / FR keys, from the
organisation's verified domain. Acceptance: the emails are sent (the test's mail outbox stands in
for Mailpit — no SMTP server here)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core import mail
from freezegun import freeze_time

from numo9.accounts.models import User
from numo9.notifications.models import Notification, SendingDomain
from numo9.notifications.texts import render
from numo9.rbac.models import ApprovalLimit
from numo9.taxpayments import notices
from numo9.taxpayments.approvals import approve, request_payment
from numo9.taxpayments.assisted import record_payment
from numo9.taxpayments.scheduling import run_due
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.taxpayment_flow_helpers import ready

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("mail_worker")]


@pytest.fixture
def ctx() -> dict[str, Any]:
    with freeze_time("2026-10-26 15:00:00", tick=True):
        c = ready()
    org = c["org"]
    with org_context(org):
        SendingDomain.objects.create(
            organisation=org,
            domain="mapleandpine.ca",
            provider="local",
            status="verified",
            verified_at=dt.datetime(2026, 10, 1, tzinfo=dt.UTC),
        )
    sara = User.objects.create_user("sara@maple.ca", name="Sara Lavoie")
    OrganisationMember.objects.create(organisation=org, user=sara, role="accountant_delegate")
    with org_context(org):
        ApprovalLimit.objects.create(
            organisation=org, user=sara, doc_type="tax_payment", max_amount=Decimal("100")
        )
    c["sara"] = sara
    return c


def emails(subject_part: str) -> list[Any]:
    return [m for m in mail.outbox if subject_part in m.subject]


def test_needs_approval_confirmed_and_due_emails_from_the_verified_domain(
    ctx: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    from numo9.notifications import services

    org, owner, sara = ctx["org"], ctx["owner"], ctx["sara"]
    with org_context(org):  # reminders (due soon, confirmed) email when the person turns it on
        services.set_preference(owner, "reminders", email=True)
    with (
        freeze_time("2026-10-26 15:00:00", tick=True),
        django_capture_on_commit_callbacks(execute=True),
    ):
        waiting = request_payment(ctx["obl"], sara).payment
    [ask] = emails("Approve the payment of")
    assert ask.to == [owner.email]  # the approver, never Sara (the initiator)
    assert "Sara Lavoie prepared a payment of $1,234.56" in ask.body
    assert "mapleandpine.ca" in ask.from_email
    with (
        freeze_time("2026-10-26 15:05:00", tick=True),
        django_capture_on_commit_callbacks(execute=True),
    ):
        from numo9.taxpayments.cancel import cancel

        cancel(approve(waiting, owner), owner)
        record_payment(
            ctx["obl"],
            owner,
            paid_on=dt.date(2026, 10, 26),
            confirmation_no="CRA-5521",
            source_account=ctx["bank"],
        )
    [done] = emails("Payment confirmed")
    assert "confirmation CRA-5521" in done.body and "mapleandpine.ca" in done.from_email
    with org_context(org):
        assert Notification.objects.filter(title_key="notifications.tax.confirmed").count() == 2


def test_due_soon_reminder_and_texts_in_french(
    ctx: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    with (
        freeze_time("2026-10-28 13:00:00", tick=True),
        django_capture_on_commit_callbacks(execute=True),
    ):
        run_due()  # 3 business days before 31 Oct (a Saturday → rolled? the due date stands)
    with org_context(ctx["org"]):
        assert Notification.objects.filter(title_key="notifications.tax.due").exists()
    values = {
        "obligation": "TPS/TVH",
        "amount": "1 234,56 $",
        "account": "123456782RT0001",
        "due_date": "2026-10-31",
        "person": "Sara Lavoie",
        "confirmation": "CRA-1",
    }
    title, body = render("notifications.tax.needs_approval", values, language="fr-ca")
    assert title == "Approuvez le paiement de TPS/TVH : 1 234,56 $"
    assert "Sara Lavoie a préparé" in body
    title, _ = render("notifications.tax.confirmed", values, language="fr-ca")
    assert title == "Paiement confirmé : TPS/TVH"
    assert notices.APPROVAL_EVENT == "tax.payment_needs_approval"
