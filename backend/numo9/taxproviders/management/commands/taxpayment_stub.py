"""``manage.py taxpayment_stub`` — the sandbox provider's controls for demos (P-06-T08).

    manage.py taxpayment_stub list --org <organisation id or exact name>
    manage.py taxpayment_stub force <ref> confirm|fail|pending|unknown --org <org>
    manage.py taxpayment_stub settings --org <org> [--outcome confirm|fail|pending|unknown]
        [--delay SECONDS] [--fail-on-nth N | --no-fail] [--fee-cents N] [--refuse-cancel yes|no]

Everything runs in the organisation's context (row-level security). The next status check of the
payment (the P-06-T13 poller, or G-09's refresh) picks the forced outcome up.
"""

from __future__ import annotations

import uuid
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

OUTCOMES = ("confirm", "fail", "pending", "unknown")


def organisation_of(value: str) -> Organisation:
    try:
        found = Organisation.objects.filter(public_id=uuid.UUID(value)).first()
    except ValueError:
        found = Organisation.objects.filter(name=value).first()
    if found is None:
        raise CommandError(f"No organisation {value!r}.")
    return found


class Command(BaseCommand):
    help = "Control the sandbox tax-payment provider (list, force an outcome, settings)."

    def add_arguments(self, parser: CommandParser) -> None:
        sub = parser.add_subparsers(dest="action", required=True)
        listing = sub.add_parser("list")
        listing.add_argument("--org", required=True)
        force = sub.add_parser("force")
        force.add_argument("ref")
        force.add_argument("outcome", choices=OUTCOMES)
        force.add_argument("--org", required=True)
        config = sub.add_parser("settings")
        config.add_argument("--org", required=True)
        config.add_argument("--outcome", choices=OUTCOMES)
        config.add_argument("--delay", type=int)
        config.add_argument("--fail-on-nth", type=int, dest="fail_on_nth")
        config.add_argument("--no-fail", action="store_true", dest="no_fail")
        config.add_argument("--fee-cents", type=int, dest="fee_cents")
        config.add_argument("--refuse-cancel", choices=("yes", "no"), dest="refuse_cancel")

    def handle(self, *args: Any, **options: Any) -> None:
        organisation = organisation_of(options["org"])
        with org_context(organisation):
            getattr(self, f"do_{options['action']}")(organisation, options)

    def do_list(self, organisation: Organisation, options: dict[str, Any]) -> None:
        from numo9.taxproviders.models import StubPayment

        rows = StubPayment.objects.order_by("created_at")
        if not rows.exists():
            self.stdout.write("No sandbox payments.")
        for row in rows:
            self.stdout.write(
                f"{row.ref}  {row.amount_cents / 100:>12.2f}  {row.raw_status:<18} "
                f"outcome={row.outcome} polls={row.polls} {row.confirmation_no}"
            )

    def do_force(self, organisation: Organisation, options: dict[str, Any]) -> None:
        from numo9.taxproviders.adapters.stub import StubTaxPaymentProvider
        from numo9.taxproviders.interface import ProviderError

        try:
            result = StubTaxPaymentProvider().force(options["ref"], options["outcome"])
        except ProviderError as error:
            raise CommandError(str(error)) from error
        self.stdout.write(
            self.style.SUCCESS(f"{result.ref} → {result.status} ({result.raw_status})")
        )

    def do_settings(self, organisation: Organisation, options: dict[str, Any]) -> None:
        from numo9.taxproviders.models import StubSettings

        row, _created = StubSettings.objects.get_or_create(organisation=organisation)
        if options["outcome"]:
            row.forced_outcome = options["outcome"]
        if options["delay"] is not None:
            row.delay_seconds = max(0, options["delay"])
        if options["no_fail"]:
            row.fail_on_nth = None
        elif options["fail_on_nth"] is not None:
            row.fail_on_nth = options["fail_on_nth"]
        if options["fee_cents"] is not None:
            row.fee_cents = max(0, options["fee_cents"])
        if options["refuse_cancel"]:
            row.refuse_cancel = options["refuse_cancel"] == "yes"
        row.save()
        self.stdout.write(
            f"outcome={row.forced_outcome} delay={row.delay_seconds}s "
            f"fail_on_nth={row.fail_on_nth} fee={row.fee_cents} refuse_cancel={row.refuse_cancel}"
        )
