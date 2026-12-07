"""``manage.py seed_training_org`` — build (or reset) the training organisation (T-03-T02).

    python manage.py seed_training_org --trainer trainer@numo9.ca            # first build
    python manage.py seed_training_org --trainer trainer@numo9.ca --reset    # before a session

The U-07 demo seed plus a revised invoice, two filed GST/HST quarters, registered assets, an
active loan and an approved pay run (``numo9.training.organisation``). Demo data only — never
real client data. ``--reset`` retires the current training organisation (renamed, cancelled,
members moved) and builds a fresh one; without it a second build is refused. The trainer's
password is read from ``TRAINING_PASSWORD`` when set (never a command-line argument); otherwise
the account must already have one or sign in through a password reset.
"""

from __future__ import annotations

import os
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.training.organisation import (
    TrainingSeedError,
    build_training_organisation,
    current_training_organisation,
    reset_training_organisation,
)


class Command(BaseCommand):
    help = "Build or reset the training organisation (demo data only)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--trainer", required=True, help="Email of the trainer (owner)")
        parser.add_argument("--reset", action="store_true", help="Retire the current one first")

    def handle(self, *args: Any, **options: Any) -> None:
        password = os.environ.get("TRAINING_PASSWORD") or None
        existing = current_training_organisation()
        try:
            if existing is not None and not options["reset"]:
                raise CommandError(
                    f"A training organisation already exists ({existing.public_id}): pass "
                    "--reset to retire it and build a fresh one."
                )
            if options["reset"]:
                result = reset_training_organisation(
                    trainer_email=options["trainer"], trainer_password=password
                )
            else:
                result = build_training_organisation(
                    trainer_email=options["trainer"], trainer_password=password
                )
        except TrainingSeedError as error:
            raise CommandError(str(error)) from error
        built = result.built
        self.stdout.write(
            f"Training organisation ready: {result.organisation.name} "
            f"({result.organisation.public_id})\n"
            f"  filed GST/HST periods: {', '.join(built['filed_periods'])}\n"
            f"  invoice revision: {built['revision']}\n"
            f"  registered assets: {', '.join(built['assets'])}\n"
            f"  loan: {built['loan']}; pay run: {built['pay_run']}"
            + (f"\n  retired: {built['retired']}" if built.get("retired") else "")
        )
