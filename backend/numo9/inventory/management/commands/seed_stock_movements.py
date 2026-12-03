"""H-10-T11 — the performance fixture of the movement analysis: the stock of the best-sellers seed
organisation (``seed_sales_facts``, H-09-T12: 500 items — 400 tracked — at 2 locations, 100,000
sales lines over the last 2 years), so the movement & cover table reads a large organisation.

    python manage.py seed_sales_facts --lines 100000 --password "$SEED_PASSWORD"
    python manage.py seed_stock_movements

Writes, with ``generate_series`` (like the facts): per tracked item × location a receipt of 45
units every 30 days over the 2 years at the item's cost (60 % of its price), and one issue per
sales line of a tracked item at its location (credit-note lines come back as positive issues, the
H-04 return) — about 100,000 movements; then the daily stock snapshots of the last 400 days
(``snapshots.backfill``: 800 pairs × 400 days) and ANALYZE. The movements bypass the movement
service as the facts bypass their builder: the service's own correctness is proven by its tests;
this is load. Idempotent: an organisation that already has movements is left as it is. Dev and
staging only: refuses with ``DEBUG`` off unless ``--force``.
"""

from __future__ import annotations

import datetime as dt
import time
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import connection, transaction

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .seed_sales_facts import DAYS, ORG_NAME

HISTORY_DAYS = 400  # the longest window (365) and its opening day, with a margin

INSERT_RECEIPTS = """
INSERT INTO inventory_stockmovement (organisation_id, public_id, created_at, updated_at, date,
    type, base_qty, unit_cost, total_cost, source_type, source_id, source_line_id, description,
    item_id, location_id, cost_basis)
SELECT %(org)s, md5(%(seed)s || 'r' || i.id || '-' || l.id || '-' || n)::uuid, now(), now(),
       CURRENT_DATE - %(days)s + 1 + n * 30, 'receipt', 45, cost, round(45 * cost, 2),
       'seed.receipt', 'SEED-R', '', 'Seed receipt', i.id, l.id, 'document'
FROM items_item i
CROSS JOIN inventory_location l
CROSS JOIN LATERAL (SELECT (3 + i.id %% 200) * 0.6 AS cost) c
CROSS JOIN generate_series(0, %(days)s / 30) AS n
WHERE i.organisation_id = %(org)s AND i.type = 'tracked' AND l.organisation_id = %(org)s
  AND l.code IN ('TOR', 'MTL')
"""

INSERT_ISSUES = """
INSERT INTO inventory_stockmovement (organisation_id, public_id, created_at, updated_at, date,
    type, base_qty, unit_cost, total_cost, source_type, source_id, source_line_id, description,
    item_id, location_id, cost_basis)
SELECT %(org)s, md5(%(seed)s || 'i' || f.id)::uuid, now(), now(), f.date, 'issue',
       -f.qty_base, CASE WHEN f.qty_base = 0 THEN 0 ELSE abs(f.cogs_base / f.qty_base) END,
       -f.cogs_base, 'seed.issue', 'SEED-I', '', 'Seed issue', f.item_id, f.location_id, 'costing'
FROM inventory_salesitemfact f
WHERE f.organisation_id = %(org)s AND f.location_id IS NOT NULL AND f.qty_base <> 0
"""


class Command(BaseCommand):
    help = "Seed the stock movements and daily snapshots of the analytics seed organisation."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--force", action="store_true", help="Run with DEBUG off")
        parser.add_argument("--history-days", type=int, default=HISTORY_DAYS)

    def handle(self, *args: Any, **options: Any) -> None:
        from ...models import StockMovement
        from ...snapshots import backfill, local_today

        if not settings.DEBUG and not options["force"]:
            raise CommandError("Dev and staging only: pass --force to seed with DEBUG off.")
        if connection.vendor != "postgresql":
            raise CommandError("PostgreSQL only.")
        organisation = Organisation.objects.filter(name=ORG_NAME).order_by("pk").first()
        if organisation is None:
            raise CommandError("Run seed_sales_facts first.")
        started = time.perf_counter()
        with org_context(organisation):
            if StockMovement.objects.exists():
                self.stdout.write(f"{ORG_NAME} ({organisation.public_id}): stock already seeded")
                return
            params: dict[str, Any] = {
                "org": organisation.pk,
                "seed": f"stock-seed-{organisation.pk}-",
                "days": DAYS,
            }
            with transaction.atomic(), connection.cursor() as cursor:
                cursor.execute(INSERT_RECEIPTS, params)
                receipts = cursor.rowcount
                cursor.execute(INSERT_ISSUES, params)
                issues = cursor.rowcount
            with connection.cursor() as cursor:
                cursor.execute("ANALYZE inventory_stockmovement")
            today = local_today(organisation)
            rows = backfill(
                organisation,
                today - dt.timedelta(days=options["history_days"]),
                today - dt.timedelta(days=1),
                today=today,
            )
        with connection.cursor() as cursor:
            cursor.execute("ANALYZE inventory_stockdailysnapshot")
        self.stdout.write(
            f"{ORG_NAME} ({organisation.public_id}): {receipts:,} receipts, {issues:,} issues, "
            f"{rows:,} snapshot rows in {time.perf_counter() - started:.0f} s"
        )
