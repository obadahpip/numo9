"""Just-in-time production read access (T-05H-T07, Agreement §14).

``grant(ticket, organisation, …)`` checks the rules — a support ticket that is not closed, the
client's written authorisation, an approver who is not the requester, at most 4 hours — then, in
one transaction:

1. applies ``sql/support_readonly.sql`` (the ``numo9_support_ro`` group: SELECT only, not
   BYPASSRLS, credentials tables revoked);
2. creates the login role ``jit_<ticket>_<random>`` with a random password, ``VALID UNTIL`` the
   expiry, ``CONNECTION LIMIT 2``, member of ``numo9_support_ro``, with
   ``default_transaction_read_only = on``, ``statement_timeout = 60s`` and ``app.current_org`` =
   the granted organisation (row-level security shows that organisation's rows only);
3. stores the ``DataAccessGrant`` and writes the audit event ``support.data_access.granted``
   (``ticket=``, the organisation, the role, the expiry, requester and approver — never the
   password);

and then comments the grant on the ticket's GitHub issue. The password is returned once, to be
handed to the engineer through the secrets channel — it is stored nowhere.

``revoke(grant, reason)`` and ``expire_due()`` (the job, every 15 minutes) end the sessions of
the role and drop it; both are audited and commented the same way. Without a ticket there is no
grant, and every grant ends within 4 hours even if the job never runs (``VALID UNTIL``).
"""

from __future__ import annotations

import datetime as dt
import logging
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from django.core.exceptions import ValidationError
from django.db import connections, transaction
from django.utils import timezone

from numo9.tenancy.models import Organisation

from .models import DataAccessGrant, Status, SupportRequest
from .tracker import TrackerError, tracker

logger = logging.getLogger("numo9.support")

GROUP_ROLE = "numo9_support_ro"
MAX_HOURS = 4
SQL = Path(__file__).parent / "sql" / "support_readonly.sql"


@dataclass(frozen=True)
class Granted:
    grant: DataAccessGrant
    password: str


def _quote(conn: Any, name: str) -> str:
    return str(conn.ops.quote_name(name))


def _ticket_meta(grant: DataAccessGrant, **extra: Any) -> dict[str, Any]:
    return {
        "ticket": grant.request.pk,
        "issue": grant.request.github_number,
        "role": grant.role_name,
        "expires_at": grant.expires_at.isoformat(),
        **extra,
    }


def _comment(item: SupportRequest, text: str) -> None:
    if item.github_number is None:
        return
    try:
        tracker().comment(item.github_number, text)
    except TrackerError as error:  # the audit event is the record; the comment is a courtesy
        logger.warning("support: comment on issue %s failed: %s", item.github_number, error)


def grant(
    ticket: int,
    organisation: Organisation,
    *,
    requested_by: str,
    approved_by: str,
    client_authorisation: str,
    reason: str,
    hours: float = MAX_HOURS,
    using: str = "default",
    now: dt.datetime | None = None,
) -> Granted:
    item = SupportRequest.objects.filter(pk=ticket).first()
    if item is None:
        raise ValidationError(f"There is no support ticket #{ticket}.", code="ticket_missing")
    if item.status == Status.CLOSED:
        raise ValidationError(f"Ticket #{ticket} is closed.", code="ticket_closed")
    if not client_authorisation.strip():
        raise ValidationError("The client's written authorisation is required.", code="no_auth")
    if not reason.strip():
        raise ValidationError("Say what will be read and why.", code="no_reason")
    if not requested_by.strip() or requested_by.strip().lower() == approved_by.strip().lower():
        raise ValidationError(
            "The approver must be someone other than the requester.", code="same_person"
        )
    if not 0 < hours <= MAX_HOURS:
        raise ValidationError(f"Access lasts at most {MAX_HOURS} hours.", code="too_long")
    started = now or timezone.now()
    expires = started + dt.timedelta(hours=hours)
    role = f"jit_{ticket}_{secrets.token_hex(4)}"
    password = secrets.token_urlsafe(24)
    conn = connections[using]
    from numo9.audit.service import record

    with transaction.atomic(using=using):
        with conn.cursor() as cursor:
            cursor.execute(SQL.read_text(encoding="utf-8"))
            name = _quote(conn, role)
            cursor.execute(
                f"CREATE ROLE {name} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS "
                "INHERIT CONNECTION LIMIT 2 PASSWORD %s VALID UNTIL %s",
                [password, expires.isoformat()],
            )
            cursor.execute(f"GRANT {GROUP_ROLE} TO {name}")
            cursor.execute(f"ALTER ROLE {name} SET default_transaction_read_only = on")
            cursor.execute(f"ALTER ROLE {name} SET statement_timeout = '60s'")
            cursor.execute(f"ALTER ROLE {name} SET app.current_org = %s", [str(organisation.pk)])
        created = DataAccessGrant.objects.using(using).create(
            request=item,
            organisation=organisation,
            role_name=role,
            requested_by=requested_by.strip()[:200],
            approved_by=approved_by.strip()[:200],
            client_authorisation=client_authorisation.strip()[:500],
            reason=reason.strip()[:500],
            granted_at=started,
            expires_at=expires,
        )
        record(
            "support.data_access.granted",
            obj=created,
            organisation=organisation,
            meta=_ticket_meta(
                created,
                requested_by=created.requested_by,
                approved_by=created.approved_by,
                client_authorisation=created.client_authorisation,
            ),
        )
    _comment(
        item,
        f"Production read access granted: role `{role}` (read-only, organisation "
        f"{organisation.public_id}), {created.granted_at:%Y-%m-%d %H:%M} UTC until "
        f"{expires:%Y-%m-%d %H:%M} UTC. Requested by {created.requested_by}, approved by "
        f"{created.approved_by}; client authorisation: {created.client_authorisation}.",
    )
    return Granted(created, password)


def _drop(grant: DataAccessGrant, using: str) -> None:
    conn = connections[using]
    with conn.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [grant.role_name])
        if cursor.fetchone() is None:
            return
        cursor.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE usename = %s",
            [grant.role_name],
        )
        cursor.execute(f"DROP ROLE {_quote(conn, grant.role_name)}")


def revoke(
    grant: DataAccessGrant, reason: str, *, using: str = "default", event: str = "revoked"
) -> DataAccessGrant:
    from numo9.audit.service import record

    with transaction.atomic(using=using):
        _drop(grant, using)
        grant.revoked_at = timezone.now()
        grant.revoked_reason = reason[:200]
        grant.save(using=using, update_fields=["revoked_at", "revoked_reason"])
        record(
            f"support.data_access.{event}",
            obj=grant,
            organisation=grant.organisation,
            meta=_ticket_meta(grant, reason=grant.revoked_reason),
        )
    _comment(grant.request, f"Production read access `{grant.role_name}` {event}: {reason}.")
    return grant


def expire_due(*, using: str = "default", now: dt.datetime | None = None) -> int:
    moment = now or timezone.now()
    due = DataAccessGrant.objects.using(using).filter(
        revoked_at__isnull=True, expires_at__lte=moment
    )
    count = 0
    for item in due.select_related("request", "organisation"):
        revoke(item, "expired", using=using, event="expired")
        count += 1
    return count
