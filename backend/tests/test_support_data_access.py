"""T-05H-T07 — production data access: a just-in-time read-only role only with a ticket, the
client's authorisation and a second-person approval; it expires within 4 hours (VALID UNTIL, then
dropped by the job); granting, revoking and expiry are logged to the audit log (ticket=) and to
the ticket's GitHub issue. The real drill on production needs the server."""

from __future__ import annotations

import datetime as dt
from io import StringIO
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection, transaction
from django.utils import timezone

from numo9.audit.models import AuditEvent
from numo9.support import access
from numo9.support.models import DataAccessGrant, Status, SupportRequest
from numo9.support.tracker import memory_tracker
from tests.support_helpers import report, reporter, reset_tracker

pytestmark = pytest.mark.django_db
AUTH = "Email from the client decision-maker, 2026-11-10 10:02 ET"


@pytest.fixture(autouse=True)
def _tracker() -> Any:
    reset_tracker()
    yield
    reset_tracker()


@pytest.fixture
def ticket() -> tuple[SupportRequest, Any]:
    browser, _, organisation = reporter()
    report(browser, organisation)
    return SupportRequest.objects.get(), organisation


def sql(query: str, params: list[Any] | None = None) -> list[tuple[Any, ...]]:
    with connection.cursor() as cursor:
        cursor.execute(query, params or [])
        return list(cursor.fetchall()) if cursor.description else []


def give(item: SupportRequest, organisation: Any, **extra: Any) -> access.Granted:
    values: dict[str, Any] = {
        "requested_by": "engineer@gma.example",
        "approved_by": "lead@gma.example",
        "client_authorisation": AUTH,
        "reason": "Read the AR control lines of INV-0042",
    }
    values.update(extra)
    return access.grant(item.pk, organisation, **values)


def test_grant_creates_an_expiring_read_only_role(ticket: tuple[SupportRequest, Any]) -> None:
    item, organisation = ticket
    before = timezone.now()

    made = give(item, organisation)

    role = made.grant.role_name
    assert role.startswith(f"jit_{item.pk}_") and len(made.password) >= 24
    [(login, bypass, super_, until, config)] = sql(
        "SELECT rolcanlogin, rolbypassrls, rolsuper, rolvaliduntil, rolconfig FROM pg_roles "
        "WHERE rolname = %s",
        [role],
    )
    assert login and not bypass and not super_
    assert dt.timedelta(hours=3, minutes=59) < until - before <= dt.timedelta(hours=4, minutes=1)
    assert "default_transaction_read_only=on" in config
    assert f"app.current_org={organisation.pk}" in config
    assert sql("SELECT pg_has_role(%s, 'numo9_support_ro', 'member')", [role]) == [(True,)]
    # Read-only: SELECT on business tables, nothing else, no credentials.
    assert sql("SELECT has_table_privilege(%s, 'ledger_journalline', 'SELECT')", [role]) == [
        (True,)
    ]
    for privilege in ("INSERT", "UPDATE", "DELETE"):
        assert sql(
            "SELECT has_table_privilege(%s, 'ledger_journalline', %s)", [role, privilege]
        ) == [(False,)]
    assert sql("SELECT has_table_privilege(%s, 'accounts_user', 'SELECT')", [role]) == [(False,)]
    # The role really can't write.
    with transaction.atomic():
        sql(f"SET LOCAL ROLE {role}")
        with pytest.raises(Exception, match="permission denied"), transaction.atomic():
            sql("INSERT INTO support_supportrequest (source) VALUES ('x')")
        sql("RESET ROLE")
    # Logged to the audit log with the ticket, and to the ticket — never the password.
    event = AuditEvent.objects.unscoped(reason="test").get(action="support.data_access.granted")
    assert event.organisation_id == organisation.pk
    assert event.meta["ticket"] == item.pk and event.meta["role"] == role
    assert event.meta["client_authorisation"] == AUTH
    [(number, comment)] = memory_tracker().comments
    assert number == item.github_number and role in comment and AUTH in comment
    assert made.password not in comment and made.password not in str(event.meta)


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"approved_by": "Engineer@gma.example"}, "same_person"),
        ({"client_authorisation": " "}, "no_auth"),
        ({"hours": 5}, "too_long"),
        ({"reason": ""}, "no_reason"),
    ],
)
def test_rules_refuse(
    ticket: tuple[SupportRequest, Any], change: dict[str, Any], code: str
) -> None:
    item, organisation = ticket
    with pytest.raises(ValidationError) as refused:
        give(item, organisation, **change)
    assert refused.value.code == code
    assert not DataAccessGrant.objects.exists()


def test_no_ticket_no_access(ticket: tuple[SupportRequest, Any]) -> None:
    item, organisation = ticket
    with pytest.raises(ValidationError) as refused:
        access.grant(
            999_999,
            organisation,
            requested_by="a",
            approved_by="b",
            client_authorisation=AUTH,
            reason="x",
        )
    assert refused.value.code == "ticket_missing"
    SupportRequest.objects.filter(pk=item.pk).update(status=Status.CLOSED)
    with pytest.raises(ValidationError):
        give(item, organisation)


def test_expired_grants_are_dropped_and_logged(ticket: tuple[SupportRequest, Any]) -> None:
    item, organisation = ticket
    made = give(item, organisation)
    assert access.expire_due() == 0  # not yet
    later = timezone.now() + dt.timedelta(hours=4, seconds=1)

    assert access.expire_due(now=later) == 1

    assert sql("SELECT 1 FROM pg_roles WHERE rolname = %s", [made.grant.role_name]) == []
    made.grant.refresh_from_db()
    assert made.grant.revoked_reason == "expired"
    assert (
        AuditEvent.objects.unscoped(reason="test")
        .filter(action="support.data_access.expired", meta__ticket=item.pk)
        .exists()
    )
    assert access.expire_due(now=later) == 0


def test_command_grant_list_revoke(ticket: tuple[SupportRequest, Any]) -> None:
    item, organisation = ticket
    out = StringIO()
    call_command(
        "data_access",
        "grant",
        "--ticket",
        str(item.pk),
        "--org",
        str(organisation.public_id),
        "--requested-by",
        "engineer@gma.example",
        "--approved-by",
        "lead@gma.example",
        "--client-authorisation",
        AUTH,
        "--reason",
        "Look at INV-0042",
        stdout=out,
    )
    assert "One-time password" in out.getvalue()
    made = DataAccessGrant.objects.get()
    listing = StringIO()
    call_command("data_access", "list", stdout=listing)
    assert made.role_name in listing.getvalue() and "active" in listing.getvalue()
    call_command("data_access", "revoke", "--grant", str(made.public_id), "--reason", "Done")
    assert sql("SELECT 1 FROM pg_roles WHERE rolname = %s", [made.role_name]) == []
    with pytest.raises(CommandError, match="already ended"):
        call_command("data_access", "revoke", "--grant", str(made.public_id), "--reason", "x")
    with pytest.raises(CommandError, match="approver"):
        call_command(
            "data_access", "grant", "--ticket", str(item.pk), "--org",
            str(organisation.public_id), "--requested-by", "a@x", "--approved-by", "a@x",
            "--client-authorisation", AUTH, "--reason", "x",
        )  # fmt: skip
