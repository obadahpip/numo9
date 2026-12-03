"""``manage.py interest_run`` — the FN-04 interest run by hand (FN-04-T07).

Prints the preview (one charge per customer and currency, its invoices and the skipped ones with
the reason) for an organisation as at a date; ``--commit`` then creates the interest invoices
(posted, or drafts with ``--drafts``) exactly as the screen's "Create" does.

    python manage.py interest_run --org <public id> --as-at 2026-11-30
    python manage.py interest_run --org <public id> --as-at 2026-11-30 --commit
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Preview (or --commit) the interest run of an organisation as at a date."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--org", required=True, help="Organisation public id.")
        parser.add_argument("--as-at", required=True, help="Charge up to this date (YYYY-MM-DD).")
        parser.add_argument("--commit", action="store_true", help="Create the interest invoices.")
        parser.add_argument("--drafts", action="store_true", help="Create them as drafts.")

    def handle(self, *args: Any, **options: Any) -> None:
        from numo9.finance.credit_accounts import CreditTermsRefused
        from numo9.finance.interest_run import commit, preview
        from numo9.tenancy.models import Organisation

        organisation = Organisation.objects.filter(public_id=options["org"]).first()
        if organisation is None:
            raise CommandError(f"No organisation {options['org']}.")
        try:
            as_at = dt.date.fromisoformat(options["as_at"])
        except ValueError as error:
            raise CommandError(f"--as-at: {error}") from error
        shown = preview(organisation, as_at)
        for charge in shown.charges:
            self.stdout.write(f"{charge.contact_name} ({charge.currency}): {charge.total:,.2f}")
            for line in charge.lines:
                self.stdout.write(f"  {line.number}: {line.amount:,.2f}")
        for line in shown.skipped:
            self.stdout.write(f"skipped {line.number}: {line.skipped}")
        self.stdout.write(f"total {shown.total:,.2f} in {len(shown.charges)} invoice(s)")
        if not options["commit"]:
            return
        try:
            result = commit(
                organisation, as_at, expected_total=shown.total, drafts=options["drafts"]
            )
        except CreditTermsRefused as error:
            raise CommandError(" ".join(error.messages)) from error
        self.stdout.write(f"created {len(result.invoices)} invoice(s), {result.total:,.2f}")
