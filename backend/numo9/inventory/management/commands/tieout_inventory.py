"""``manage.py tieout_inventory`` — GL Inventory per account against the stock valuation
(H-04-T17).

For every organisation with stock movements (or those named by ``--org``): per inventory account,
the GL balance (accounting book), the valuation (Σ movement total cost of the items posting
there) and the difference (``numo9.inventory.tieout``). Any difference prints the organisation
and the figures and fails the command (exit code 1). ``--load`` posts a small fixture first (an
organisation with receipts, an invoice, an adjustment and a transfer through the real services);
``--inject-mismatch`` adds a 0.01 manual journal to an inventory account of the fixture — the
canary that proves the gate can go red.

    python manage.py tieout_inventory --load
    python manage.py tieout_inventory --load --inject-mismatch   # exit 1
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Inventory tie-out: GL Inventory per account = stock valuation (Σ movements)."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--load", action="store_true", help="Post the inventory fixture first.")
        parser.add_argument("--org", action="append", default=[], help="Organisation public id.")
        parser.add_argument(
            "--as-of", dest="as_of", default=None, help="Tie out as at this date (YYYY-MM-DD)."
        )
        parser.add_argument(
            "--inject-mismatch",
            action="store_true",
            help="Canary: post 0.01 to an inventory account of the fixture — the gate must fail.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        import datetime as dt

        from numo9.inventory.models import StockMovement
        from numo9.inventory.tieout import tieout
        from numo9.tenancy.models import Organisation

        if options["load"] or options["inject_mismatch"]:
            from numo9.inventory.fixtures import load_fixture

            fixture = load_fixture(inject_mismatch=options["inject_mismatch"])
            if not options["org"]:
                options["org"] = [str(fixture.public_id)]
        as_of = dt.date.fromisoformat(options["as_of"]) if options["as_of"] else None
        with_stock = StockMovement._base_manager.values_list("organisation_id", flat=True)
        organisations = Organisation.objects.filter(pk__in=with_stock).order_by("pk")
        if options["org"]:
            organisations = Organisation.objects.filter(public_id__in=options["org"])
        failures = 0
        checked = 0
        for organisation in organisations:
            checked += 1
            for row in tieout(organisation, as_of):
                label = str(row.account) if row.account is not None else "(no inventory account)"
                line = (
                    f"{organisation.name}: {label} GL {row.gl:,.2f} · valuation "
                    f"{row.valuation:,.2f} · difference {row.difference:,.2f}"
                )
                if row.difference != 0:
                    failures += 1
                    self.stdout.write(f"FAIL {line}")
                else:
                    self.stdout.write(f"ok   {line}")
        if failures:
            raise CommandError(f"tieout_inventory: {failures} account(s) don't tie out")
        self.stdout.write(f"tieout_inventory: {checked} organisation(s), GL Inventory = valuation")
