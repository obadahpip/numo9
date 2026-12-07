"""P-06-T08 — the sandbox control panel: Django admin actions + management command to force
Confirmed / Failed / Pending. Acceptance: an admin action changes the stub status."""

from __future__ import annotations

from io import StringIO
from typing import Any

import pytest
from django.core.management import CommandError, call_command
from django.test import Client

from numo9.accounts.models import User
from numo9.taxproviders.adapters.stub import StubTaxPaymentProvider
from numo9.taxproviders.models import StubPayment, StubSettings
from numo9.tenancy.context import org_context
from tests.taxprovider_helpers import org, request

pytestmark = pytest.mark.django_db
PASSWORD = "correct-horse-battery-staple"  # noqa: S105 (test fixture)


def pending_payment(organisation: Any, key: str = "k1") -> str:
    with org_context(organisation):
        StubSettings.objects.update_or_create(
            organisation=organisation, defaults={"forced_outcome": "pending"}
        )
        return StubTaxPaymentProvider().initiate(request(organisation), key).ref


def stub_status(organisation: Any, ref: str) -> str:
    with org_context(organisation):
        return StubTaxPaymentProvider().status(ref).status


@pytest.mark.parametrize(
    ("action", "status"),
    [("force_confirm", "confirmed"), ("force_fail", "failed"), ("force_unknown", "needs_review")],
)
def test_admin_action_changes_the_stub_status(action: str, status: str) -> None:
    a = org()
    ref = pending_payment(a)
    assert stub_status(a, ref) == "submitted"
    staff = User.objects.create_superuser("ops@example.com", PASSWORD, name="Ops")
    client = Client()
    client.force_login(staff)
    with org_context(a):
        pk = StubPayment.objects.get(ref=ref).pk
    page = client.get("/admin/taxproviders/stubpayment/")
    assert page.status_code == 200 and ref in page.content.decode()
    response = client.post(
        "/admin/taxproviders/stubpayment/",
        {"action": action, "_selected_action": [str(pk)]},
        follow=True,
    )
    assert response.status_code == 200
    assert stub_status(a, ref) == status
    if status == "confirmed":
        with org_context(a):
            assert StubPayment.objects.get(ref=ref).confirmation_no


def test_admin_force_pending_and_final_payment_left_alone() -> None:
    a = org()
    ref = pending_payment(a)
    staff = User.objects.create_superuser("ops@example.com", PASSWORD, name="Ops")
    client = Client()
    client.force_login(staff)
    with org_context(a):
        pk = StubPayment.objects.get(ref=ref).pk
    for action in ("force_confirm", "force_pending"):
        client.post(
            "/admin/taxproviders/stubpayment/",
            {"action": action, "_selected_action": [str(pk)]},
            follow=True,
        )
    assert stub_status(a, ref) == "confirmed"  # already final: pending refused, reported


def test_admin_is_staff_only() -> None:
    plain = User.objects.create_user("owner@example.com", PASSWORD, name="Owner")
    client = Client()
    client.force_login(plain)
    response = client.get("/admin/taxproviders/stubpayment/")
    assert response.status_code == 302


def test_management_command_list_force_and_settings() -> None:
    a = org("Command Co.")
    ref = pending_payment(a)
    out = StringIO()
    call_command("taxpayment_stub", "list", "--org", "Command Co.", stdout=out)
    assert ref in out.getvalue() and "pending" in out.getvalue()
    out = StringIO()
    call_command("taxpayment_stub", "force", ref, "fail", "--org", str(a.public_id), stdout=out)
    assert "failed" in out.getvalue()
    assert stub_status(a, ref) == "failed"
    with pytest.raises(CommandError):
        call_command("taxpayment_stub", "force", ref, "confirm", "--org", "Command Co.")
    out = StringIO()
    call_command(
        "taxpayment_stub",
        "settings",
        "--org",
        "Command Co.",
        "--outcome",
        "confirm",
        "--delay",
        "120",
        "--fail-on-nth",
        "3",
        "--refuse-cancel",
        "yes",
        stdout=out,
    )
    with org_context(a):
        row = StubSettings.objects.get()
    assert (row.forced_outcome, row.delay_seconds, row.fail_on_nth, row.refuse_cancel) == (
        "confirm",
        120,
        3,
        True,
    )
    with pytest.raises(CommandError):
        call_command("taxpayment_stub", "list", "--org", "Nobody Inc.")
