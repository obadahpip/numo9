"""``manage.py seed_payments_harness [--email …] [--json]`` (P-01-T19): the test-mode payments
harness organisation, connected to Stripe in test mode (see ``numo9.payments.harness``).
Idempotent; refuses live keys."""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.payments.harness import LiveModeRefused, seed


class Command(BaseCommand):
    help = "Create (once) the test-mode payments harness organisation and connect it to Stripe."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--email", default="harness@numo9.test", help="Owner's email")
        parser.add_argument("--json", action="store_true", help="Print JSON")

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            result = seed(options["email"])
        except LiveModeRefused as error:
            raise CommandError(
                "The payments harness runs in Stripe test mode only (live key configured)."
            ) from error
        if options["json"]:
            self.stdout.write(json.dumps(result, indent=2))
            return
        self.stdout.write(
            f"{'created' if result['created'] else 'found'} organisation {result['organisation']} "
            f"· Stripe {result['account']} ({result['mode']}, {result['status']}) · owner "
            f"{result['owner']}"
        )
        self.stdout.write(
            f"test card {result['test_cards']['succeeds']}; PAD {result['test_pad']['succeeds']}"
        )
