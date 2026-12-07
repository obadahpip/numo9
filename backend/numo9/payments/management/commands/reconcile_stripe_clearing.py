"""``manage.py reconcile_stripe_clearing`` (P-01-T11): Stripe Clearing vs the Stripe balance.

    manage.py reconcile_stripe_clearing                 # every connected organisation
    manage.py reconcile_stripe_clearing --org <uuid>    # one organisation
    manage.py reconcile_stripe_clearing --json          # machine-readable
    manage.py reconcile_stripe_clearing --check         # exit 1 if any difference isn't 0.00

See ``numo9.payments.reconcile`` for what is compared. Reads Stripe (balance, recent balance
transactions); writes nothing.
"""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.payments.errors import GatewayError
from numo9.payments.reconcile import clearing_report, connected_gateways
from numo9.tenancy.models import Organisation


class Command(BaseCommand):
    help = "Compare each organisation's Stripe Clearing account with its Stripe balance."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--org", default="", help="Public id of one organisation")
        parser.add_argument("--json", action="store_true", help="Print JSON")
        parser.add_argument("--check", action="store_true", help="Exit 1 on any difference")

    def handle(self, *args: Any, **options: Any) -> None:
        organisation = None
        if options["org"]:
            organisation = Organisation.objects.filter(public_id=options["org"]).first()
            if organisation is None:
                raise CommandError("No organisation with that id.")
        reports: list[dict[str, Any]] = []
        unreachable = 0
        for gateway in connected_gateways(organisation):
            try:
                reports.append(clearing_report(gateway))
            except GatewayError as error:
                unreachable += 1
                self.stderr.write(
                    f"{gateway.masked_account}: Stripe not reachable ({error.reason})"
                )
        if options["json"]:
            self.stdout.write(json.dumps(reports, default=str, indent=2))
        else:
            for row in reports:
                self.stdout.write(
                    f"{row['organisation']} {row['account']} {row['currency']}: clearing "
                    f"{row['clearing_balance']} · Stripe {row['stripe_balance']} + unbooked fees "
                    f"{row['unbooked_fees']} = {row['stripe_before_fees']} · difference "
                    f"{row['difference']}"
                    + (
                        f" · waiting payouts {', '.join(row['waiting_payouts'])}"
                        if row["waiting_payouts"]
                        else ""
                    )
                )
        off = [r for r in reports if r["difference"] != 0]
        self.stdout.write(f"{len(reports)} account(s) checked, {len(off)} with a difference")
        if options["check"] and (off or unreachable):
            raise CommandError(f"{len(off)} difference(s), {unreachable} unreachable")
