"""``manage.py data_access`` — just-in-time production read access (T-05H-T07).

    python manage.py data_access grant --ticket 1234 --org <organisation public id> \\
        --requested-by "engineer@gma" --approved-by "lead@gma" \\
        --client-authorisation "Email from <decision-maker role>, 2026-11-10 10:02 ET" \\
        --reason "Read the AR control lines of INV-0042" [--hours 4]
    python manage.py data_access list
    python manage.py data_access revoke --grant <grant id> --reason "Investigation done"
    python manage.py data_access expire          # also the job numo9.support.expire_data_access

Run with the admin database role (``DATABASE_URL`` of a role with CREATEROLE), never the
application role. ``grant`` prints the login role and its one-time password: hand it over through
the secrets channel, never in the ticket. Procedure: docs/runbook/data-access.md.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.utils import timezone

from numo9.support import access
from numo9.support.models import DataAccessGrant
from numo9.tenancy.models import Organisation


class Command(BaseCommand):
    help = "Grant, list, revoke or expire just-in-time read-only production access (T-05H-T07)."

    def add_arguments(self, parser: CommandParser) -> None:
        sub = parser.add_subparsers(dest="action", required=True)
        give = sub.add_parser("grant")
        give.add_argument("--ticket", type=int, required=True)
        give.add_argument("--org", required=True, help="Organisation public id")
        give.add_argument("--requested-by", required=True)
        give.add_argument("--approved-by", required=True)
        give.add_argument("--client-authorisation", required=True)
        give.add_argument("--reason", required=True)
        give.add_argument("--hours", type=float, default=access.MAX_HOURS)
        sub.add_parser("list")
        stop = sub.add_parser("revoke")
        stop.add_argument("--grant", required=True)
        stop.add_argument("--reason", required=True)
        sub.add_parser("expire")

    def handle(self, *args: Any, **options: Any) -> None:
        action = options["action"]
        try:
            getattr(self, f"_{action}")(options)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from None

    def _grant(self, options: dict[str, Any]) -> None:
        organisation = Organisation.objects.filter(public_id=options["org"]).first()
        if organisation is None:
            raise CommandError(f"No organisation {options['org']}.")
        made = access.grant(
            options["ticket"],
            organisation,
            requested_by=options["requested_by"],
            approved_by=options["approved_by"],
            client_authorisation=options["client_authorisation"],
            reason=options["reason"],
            hours=options["hours"],
        )
        self.stdout.write(
            f"Granted {made.grant.role_name} for ticket #{options['ticket']} until "
            f"{made.grant.expires_at:%Y-%m-%d %H:%M} UTC (read-only, organisation "
            f"{organisation.public_id}).\n"
            f"One-time password (secrets channel only, never the ticket): {made.password}"
        )

    def _list(self, options: dict[str, Any]) -> None:
        now = timezone.now()
        for item in DataAccessGrant.objects.select_related("request")[:100]:
            state = (
                f"revoked {item.revoked_reason}"
                if item.revoked_at
                else ("expired (not yet dropped)" if item.expires_at <= now else "active")
            )
            self.stdout.write(
                f"{item.public_id}  {item.role_name:<24} ticket #{item.request_id:<6} "
                f"until {item.expires_at:%Y-%m-%d %H:%M}  {state}"
            )

    def _revoke(self, options: dict[str, Any]) -> None:
        item = DataAccessGrant.objects.filter(public_id=options["grant"]).first()
        if item is None:
            raise CommandError(f"No grant {options['grant']}.")
        if item.revoked_at:
            raise CommandError(f"{item.role_name} was already ended ({item.revoked_reason}).")
        access.revoke(item, options["reason"])
        self.stdout.write(f"Revoked {item.role_name}.")

    def _expire(self, options: dict[str, Any]) -> None:
        self.stdout.write(f"Expired {access.expire_due()} grant(s).")
