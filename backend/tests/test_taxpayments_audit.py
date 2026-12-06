"""G-09-T26 — audit entries for every action (initiate, approve, cancel, record, confirm) with the
actor and IP address. Acceptance: the audit viewer shows the chain."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.utils import translation
from freezegun import freeze_time

from numo9.audit.context import audit_context
from numo9.audit.models import AuditEvent
from numo9.audit.presenter import action_label
from numo9.audit.query import SCOPES
from numo9.rbac.models import ApprovalLimit
from numo9.taxpayments.approvals import approve, request_payment
from numo9.taxpayments.assisted import record_payment
from numo9.taxpayments.cancel import cancel
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.taxpayment_flow_helpers import ready
from tests.taxpayment_helpers import D

pytestmark = pytest.mark.django_db

IP = "203.0.113.7"


def as_person(user: Any) -> Any:
    return audit_context(kind="user", user=user, label=user.name, ip=IP, user_agent="pytest")


def chain(org: Any, payment: Any) -> list[tuple[str, str, str | None, list[Any]]]:
    rows = AuditEvent.platform_events.filter(
        organisation=org, object_type="taxpayments.TaxPayment", object_id=str(payment.public_id)
    ).order_by("created_at", "id")
    return [(e.action, e.actor_label, e.ip, e.changes["status"]) for e in rows]


def test_every_action_is_audited_with_actor_and_ip() -> None:
    from numo9.accounts.models import User

    with freeze_time("2026-10-25 15:00:00", tick=True):
        ctx = ready()
        org, obl, omar = ctx["org"], ctx["obl"], ctx["owner"]
        sara = User.objects.create_user("sara@maple.ca", name="Sara Lavoie")
        OrganisationMember.objects.create(organisation=org, user=sara, role="accountant_delegate")
        with org_context(org):
            ApprovalLimit.objects.create(
                organisation=org, user=sara, doc_type="tax_payment", max_amount=Decimal("500")
            )
        with as_person(sara):
            first = request_payment(obl, sara).payment  # over Sara's limit → awaiting approval
        with as_person(omar):
            approve(first, omar)
            cancel(first, omar, "Paying on the CRA site instead")
            recorded = record_payment(
                obl,
                omar,
                paid_on=D(2026, 10, 24),
                confirmation_no="CRA-5521",
                source_account=ctx["bank"],
            )

    assert chain(org, first) == [
        ("taxpayments.payment.initiated", "Sara Lavoie", IP, [None, "awaiting_approval"]),
        ("taxpayments.payment.approved", "Omar Haddad", IP, ["awaiting_approval", "initiated"]),
        ("taxpayments.payment.cancelled", "Omar Haddad", IP, ["initiated", "cancelled"]),
    ]
    assert chain(org, recorded) == [
        ("taxpayments.payment.recorded", "Omar Haddad", IP, [None, "initiated"]),
        ("taxpayments.payment.confirmed", "Omar Haddad", IP, ["initiated", "confirmed"]),
    ]
    events = AuditEvent.platform_events.filter(organisation=org, action__startswith="taxpayments.")
    cancelled = events.get(action="taxpayments.payment.cancelled")
    assert cancelled.meta["note"] == "Paying on the CRA site instead"
    assert cancelled.actor_user == omar and cancelled.user_agent == "pytest"
    confirmed = events.get(action="taxpayments.payment.confirmed")
    assert confirmed.meta["confirmation_no"] == "CRA-5521"
    assert confirmed.meta["amount"] == "1234.56" and confirmed.meta["route"] == "assisted"
    assert all("key" not in e.meta for e in events)  # never the idempotency key


def test_poller_moves_are_attributed_to_the_system_job() -> None:
    from numo9.taxpayments.payments import start_payment
    from numo9.taxpayments.provider_route import send
    from numo9.taxproviders.adapters.stub import StubTaxPaymentProvider
    from numo9.taxproviders.poller import poll_due

    with freeze_time("2026-10-20 15:00:00", tick=True):
        ctx = ready()
        org = ctx["org"]
        pay = send(start_payment(ctx["obl"], user=ctx["owner"]).payment)
        with org_context(org):
            StubTaxPaymentProvider().force(pay.provider_ref, "confirm")
    with freeze_time("2026-10-20 15:06:00", tick=True):
        poll_due()
    actions = [row[0] for row in chain(org, pay)]
    assert actions == [
        "taxpayments.payment.initiated",
        "taxpayments.payment.submitted",
        "taxpayments.payment.confirmed",
    ]
    confirmed = AuditEvent.platform_events.get(
        organisation=org, action="taxpayments.payment.confirmed"
    )
    assert confirmed.actor_user is None and confirmed.meta["source"] == "poller"


def test_audit_viewer_labels_and_scope() -> None:
    assert action_label("taxpayments.payment.recorded") == (
        "Tax payment recorded (paid on the agency's site)"
    )
    with translation.override("fr-ca"):
        assert action_label("taxpayments.payment.approved") == "Paiement fiscal approuvé"
    assert "taxpayments.TaxPayment" in SCOPES["tax_payments"]
