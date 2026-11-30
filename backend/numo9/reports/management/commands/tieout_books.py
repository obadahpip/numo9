"""``manage.py tieout_books`` — the two-book release gate (K-07-T20, ADR-0008 §2).

Loads the ledger fixtures (``--load``: the year-end fixture of C-06-T10 and the Phase 1 fixtures
of C-03-T16) and, for every organisation with posted journals (or those named by ``--org``),
over the span of its journals:

- the trial balance of each book is zero (TB(accounting) = TB(tax) = 0);
- the Book Reconciliation (K-07-T11) has no account whose columns don't add up and nets to 0.00
  against the two income statements;
- the Schedule 1 reconciliation (K-07-T12) gives the tax book's net income.

Any drift prints the organisation and the figures and fails the command (exit code 1). CI runs it
on every push and also with ``--inject-drift`` (a 0.01 drift added to the tax book's net income),
which must fail — proof that the gate can go red.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Max, Min

ZERO = Decimal("0.00")


class Command(BaseCommand):
    help = "Two-book release gate: TB per book = 0 and the Book Reconciliation nets to 0.00."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--load", action="store_true", help="Load the ledger fixtures first.")
        parser.add_argument("--org", action="append", default=[], help="Organisation public id.")
        parser.add_argument(
            "--inject-drift",
            action="store_true",
            help="Canary: add 0.01 to the tax book's net income — the gate must fail.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        from numo9.ledger.models import LOCKED_STATUSES, JournalEntry
        from numo9.tenancy.models import Organisation

        if options["load"]:
            from numo9.ledger import phase1_fixtures, year_end_fixture

            year_end_fixture.load()
            phase1_fixtures.load()
        organisations = Organisation.objects.all().order_by("pk")
        if options["org"]:
            organisations = organisations.filter(public_id__in=options["org"])
        failures: list[str] = []
        checked = 0
        for organisation in organisations:
            span = JournalEntry._base_manager.filter(
                organisation=organisation, status__in=sorted(LOCKED_STATUSES)
            ).aggregate(start=Min("date"), end=Max("date"))
            if span["start"] is None:
                continue
            checked += 1
            failures += self.tie_out(
                organisation, span["start"], span["end"], drift=options["inject_drift"]
            )
        for failure in failures:
            self.stderr.write(failure)
        if failures:
            raise CommandError(
                f"tieout_books: {len(failures)} drift(s) in {checked} organisation(s)"
            )
        self.stdout.write(f"tieout_books: {checked} organisation(s), both books reconcile")

    def tie_out(self, organisation: Any, start: Any, end: Any, *, drift: bool) -> list[str]:
        from numo9.ledger import balances
        from numo9.reports.book_reconciliation import book_reconciliation, schedule1
        from numo9.tenancy.context import org_context

        name = f"{organisation.name} ({organisation.public_id})"
        out: list[str] = []
        with org_context(organisation):
            for book in balances.BOOKS:
                total = sum(balances.balances(book, as_of=end).values(), ZERO)
                if total != ZERO:
                    out.append(f"{name}: the {book} book's trial balance is {total:.2f}, not 0.00")
            result = book_reconciliation(organisation, date_from=start, date_to=end)
            schedule = schedule1(organisation, date_from=start, date_to=end)
        if drift:
            result.summary.tax_net_income += Decimal("0.01")
        for row in result.drift:
            out.append(f"{name}: {row.account.code} differs by {row.difference:.2f}")
        if result.summary.difference != ZERO:
            out.append(
                f"{name}: accounting NI {result.summary.accounting_net_income:.2f} + adjustments "
                f"{result.summary.adjustments:.2f} ≠ tax NI {result.summary.tax_net_income:.2f} "
                f"(difference {result.summary.difference:.2f})"
            )
        if schedule.difference != ZERO:
            out.append(f"{name}: Schedule 1 is off by {schedule.difference:.2f}")
        return out
