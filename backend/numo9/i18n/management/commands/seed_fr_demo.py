"""``manage.py seed_fr_demo --owner EMAIL [--password …] [--force]`` (X-02-T46).

Creates the French demo organisation (``numo9.i18n.demo``): Montréal, registered for QST,
French contacts and a French revised invoice. Idempotent. Dev and staging only: it refuses with
DEBUG off unless --force.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.i18n.demo import NAME, build_fr_demo


class Command(BaseCommand):
    help = "Create the French demo organisation (Montréal, QST, French contacts and invoice)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--owner", required=True, help="Email of the demo owner")
        parser.add_argument("--password", help="Password of a new owner (default: none)")
        parser.add_argument("--force", action="store_true", help="Run with DEBUG off")

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG and not options["force"]:
            raise CommandError("seed_fr_demo is for dev and staging: pass --force to run it here.")
        demo = build_fr_demo(options["owner"], options.get("password"))
        if not demo.created:
            self.stdout.write(f"{NAME} already exists ({demo.organisation.public_id}).")
            return
        self.stdout.write(
            f"{NAME} created ({demo.organisation.public_id}): {len(demo.contacts)} contacts, "
            f"invoice {demo.invoice.number} revised."
        )
