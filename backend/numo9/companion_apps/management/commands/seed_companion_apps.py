"""``manage.py seed_companion_apps`` (W-02-T25): register Numo9 Bank, Numo9 Receipts and
Numo9 Commerce (planned) from the shipped manifests — idempotent; a deploy step."""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand

from numo9.companion_apps.seed import seed


class Command(BaseCommand):
    help = "Register Numo9's own companion apps from the shipped manifests (idempotent)."

    def handle(self, *args: Any, **options: Any) -> None:
        for version in seed():
            app = version.app
            self.stdout.write(f"{app.key} {version.version}: {version.status}, app {app.status}")
