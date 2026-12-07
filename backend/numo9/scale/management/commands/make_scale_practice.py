"""``manage.py make_scale_practice --orgs 500 --lines 100000 --scratch`` (S-05-T10).

Builds the S-06 scale-target dataset on a staging-sized database: one practice, ``--orgs``
client organisations with ``--lines`` posted journal lines each (Canadian tax codes by the
organisation's province), ``--bank-lines`` bank statement lines, ``--documents`` documents and
``--contacts`` contacts (``numo9.scale.fixtures.make_scale_practice``). ``--distribution
realistic`` varies the organisations' sizes instead of making them all ``--lines``. Scratch or
staging databases only (DEBUG or NUMO9_ALLOW_FIXTURES=1, and --scratch). Run again to add more
organisations.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.scale.fixtures import FixtureRefused, make_scale_practice


class Command(BaseCommand):
    help = "Generate the scale practice: N organisations × M journal lines (scratch only)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--orgs", type=int, default=500)
        parser.add_argument("--lines", type=int, default=100_000)
        parser.add_argument("--documents", type=int, default=2000)
        parser.add_argument("--bank-lines", type=int, default=5000)
        parser.add_argument("--contacts", type=int, default=50)
        parser.add_argument("--distribution", choices=["flat", "realistic"], default="flat")
        parser.add_argument("--seed", type=int, default=1)
        parser.add_argument("--practice", default="Fixture Scale Practice LLP")
        parser.add_argument("--admin-email", default="scale-admin@example.com")
        parser.add_argument("--password", default=None, help="Let the admin sign in (k6).")
        parser.add_argument(
            "--scratch", action="store_true", help="Confirm this is a scratch/staging database."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if not options["scratch"]:
            raise CommandError("Pass --scratch to confirm this is a scratch or staging database.")
        counts = ("lines", "documents", "bank_lines", "contacts")
        if options["orgs"] < 1 or any(options[name] < 0 for name in counts):
            raise CommandError("--orgs must be at least 1; the other counts not negative.")
        step = max(options["orgs"] // 20, 1)

        def progress(done: int, total: int) -> None:
            if done % step == 0 or done == total:
                self.stdout.write(f"  {done}/{total} organisations")

        try:
            report = make_scale_practice(
                orgs=options["orgs"],
                lines=options["lines"],
                documents=options["documents"],
                bank_lines=options["bank_lines"],
                contacts=options["contacts"],
                distribution=options["distribution"],
                seed=options["seed"],
                practice_name=options["practice"],
                admin_email=options["admin_email"],
                password=options["password"],
                progress=progress,
            )
        except FixtureRefused as error:
            raise CommandError(str(error)) from None
        practice = getattr(report.practice, "public_id", "")
        provinces = ", ".join(f"{p} {n}" for p, n in sorted(report.provinces.items()))
        self.stdout.write(
            f"practice {practice}: {len(report.organisations)} organisations, "
            f"{report.lines:,} journal lines, {report.statement_lines:,} bank lines, "
            f"{report.documents:,} documents, {report.contacts:,} contacts "
            f"({provinces}), {report.seconds:.1f} s"
        )
