"""``manage.py tieout_loans`` — every loan's ledger balance against its schedule (FN-03-T12).

For every organisation with loans (or those named by ``--org``): per active or paid-off loan, the
loan account's balance in the ledger, what the schedule says is owed after the payments posted and
the difference (``numo9.finance.tieout``). Any difference prints the organisation, the loan and
the figures and fails the command (exit code 1). ``--load`` posts the loan fixture first (an
organisation whose car loan went through every FN-03 path: payments by the daily job, a bank match
with an extra payment, an accrual and its reversal — ``numo9.finance.fixtures``);
``--inject-mismatch`` adds a 0.01 manual journal to the fixture's loan account — the canary that
proves the gate can go red.

    python manage.py tieout_loans --load
    python manage.py tieout_loans --load --inject-mismatch   # exit 1
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Loan tie-out: loan account balance in the ledger = schedule balance after postings."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--load", action="store_true", help="Post the loan fixture first.")
        parser.add_argument("--org", action="append", default=[], help="Organisation public id.")
        parser.add_argument(
            "--inject-mismatch",
            action="store_true",
            help="Canary: post 0.01 to the fixture's loan account — the gate must fail.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        from numo9.finance.models import Loan
        from numo9.finance.tieout import tieout
        from numo9.tenancy.models import Organisation

        if options["load"] or options["inject_mismatch"]:
            from numo9.finance.fixtures import load_fixture

            fixture = load_fixture(inject_mismatch=options["inject_mismatch"])
            if not options["org"]:
                options["org"] = [str(fixture.public_id)]
        with_loans = Loan._base_manager.values_list("organisation_id", flat=True)
        organisations = Organisation.objects.filter(pk__in=with_loans).order_by("pk")
        if options["org"]:
            organisations = Organisation.objects.filter(public_id__in=options["org"])
        failures = checked = 0
        for organisation in organisations:
            for row in tieout(organisation):
                checked += 1
                line = (
                    f"{organisation.name}: {row.loan.label} ledger {row.ledger:,.2f} · schedule "
                    f"{row.schedule:,.2f} · difference {row.difference:,.2f}"
                )
                if row.ok:
                    self.stdout.write(f"ok   {line}")
                else:
                    failures += 1
                    self.stdout.write(f"FAIL {line}")
        if failures:
            raise CommandError(f"tieout_loans: {failures} loan(s) don't tie out")
        self.stdout.write(f"tieout_loans: {checked} loan(s), ledger = schedule")
