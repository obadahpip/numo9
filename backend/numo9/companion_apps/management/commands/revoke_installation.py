"""``manage.py revoke_installation <installation id> --reason "…"`` (W-02-T11, incident use).

Uninstalls one installation at once, whatever its organisation's state, exactly like the
organisation's own uninstall (tokens revoked, client disabled, webhooks removed, add-on ended,
data kept), recorded in the audit log with the reason.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from numo9.companion_apps.models import AppInstallation, InstallStatus
from numo9.companion_apps.services import end_installation
from numo9.tenancy.context import org_context


class Command(BaseCommand):
    help = "Uninstall one companion-app installation now (incident use; audited)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("installation", help="Public id of the installation.")
        parser.add_argument("--reason", required=True)

    def handle(self, *args: Any, **options: Any) -> None:
        row = (
            AppInstallation._base_manager.select_related("organisation")
            .filter(public_id=options["installation"])
            .first()
        )
        if row is None:
            raise CommandError("No such installation.")
        if row.status == InstallStatus.UNINSTALLED:
            self.stdout.write("Already uninstalled.")
            return
        with transaction.atomic(), org_context(row.organisation):
            locked = AppInstallation.objects.select_for_update().get(pk=row.pk)
            end_installation(locked, reason=f"incident: {options['reason']}")
        self.stdout.write(self.style.SUCCESS(f"Installation {row.public_id} uninstalled."))
