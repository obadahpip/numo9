"""``manage.py tieout_stocklevels`` — cached stock levels against the stock movements (H-03-T13).

For every organisation with stock levels or movements (or those named by ``--org``): per item ×
location, ``StockLevel.qty_on_hand`` against Σ movement ``base_qty``
(``numo9.inventory.tieout.stocklevel_tieout``). Any difference — including movements whose
level row is missing — prints the organisation, item, location and the figures and fails the
command (exit code 1). The cache is written in the movement's own transaction (H-03-T05), so a
difference means it was changed around ``StockLevelService``; the movements are the record.

``--load`` posts the H-04 inventory fixture first (receipts, invoice and revision, credit note,
adjustment, transfer, reversal through the real services); ``--inject-drift`` then adds one unit
to a cached level with a raw update — the canary that proves the gate can go red.

    python manage.py tieout_stocklevels --load
    python manage.py tieout_stocklevels --inject-drift   # exit 1
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Stock-level tie-out: cached on hand per item × location = Σ stock movements."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--load", action="store_true", help="Post the inventory fixture first.")
        parser.add_argument("--org", action="append", default=[], help="Organisation public id.")
        parser.add_argument(
            "--inject-drift",
            action="store_true",
            help="Canary: add 1 to a cached level of the fixture — the gate must fail.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        from django.db.models import F

        from numo9.inventory.models import StockLevel, StockMovement
        from numo9.inventory.tieout import stocklevel_tieout
        from numo9.tenancy.models import Organisation

        if options["load"] or options["inject_drift"]:
            from numo9.inventory.fixtures import load_fixture

            fixture = load_fixture()
            if options["inject_drift"]:
                level = (
                    StockLevel._base_manager.filter(organisation_id=fixture.pk)
                    .order_by("item_id", "location_id")
                    .first()
                )
                if level is None:  # pragma: no cover — the fixture always receives stock
                    raise CommandError("tieout_stocklevels: the fixture has no stock level")
                StockLevel._base_manager.filter(pk=level.pk).update(
                    qty_on_hand=F("qty_on_hand") + Decimal(1)
                )
            if not options["org"]:
                options["org"] = [str(fixture.public_id)]
        if options["org"]:
            organisations = Organisation.objects.filter(public_id__in=options["org"])
        else:
            with_stock = {
                *StockMovement._base_manager.values_list("organisation_id", flat=True),
                *StockLevel._base_manager.values_list("organisation_id", flat=True),
            }
            organisations = Organisation.objects.filter(pk__in=with_stock)
        failures = checked = pairs = 0
        for organisation in organisations.order_by("pk"):
            checked += 1
            rows = stocklevel_tieout(organisation)
            pairs += len(rows)
            names = _names(rows)
            for row in rows:
                if row.difference == 0:
                    continue
                failures += 1
                item, location = (
                    names[0].get(row.item_id, row.item_id),
                    names[1].get(row.location_id, row.location_id),
                )
                cached = "missing" if row.level is None else f"{row.level:,f}"
                self.stdout.write(
                    f"FAIL {organisation.name}: {item} @ {location} level {cached} · movements "
                    f"{row.movements:,f} · difference {row.difference:,f}"
                )
        if failures:
            raise CommandError(
                f"tieout_stocklevels: {failures} stock level(s) differ from their movements"
            )
        self.stdout.write(
            f"tieout_stocklevels: {checked} organisation(s), {pairs} item × location pair(s), "
            "on hand = Σ movements"
        )


def _names(rows: list[Any]) -> tuple[dict[int, str], dict[int, str]]:
    from numo9.inventory.models import Location
    from numo9.items.models import Item

    items = dict(
        Item._base_manager.filter(pk__in={r.item_id for r in rows}).values_list("pk", "code")
    )
    locations = dict(
        Location._base_manager.filter(pk__in={r.location_id for r in rows}).values_list(
            "pk", "name"
        )
    )
    return {k: str(v) for k, v in items.items()}, {k: str(v) for k, v in locations.items()}
