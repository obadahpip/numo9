"""H-10-T11 — Python timing harness of the movement & cover API, for machines without k6: the
same requests as ``tools/perf/k6/movement-analysis.js`` against the seeded organisation
(``seed_sales_facts`` + ``seed_stock_movements``), timed end to end through the API (Django test
client signed in as the seeded owner: middleware, permission, entitlement, snapshot check, the
analysis SQL, classification, sorting, JSON) and reported as p50 / p95 / max per request kind.

    python manage.py time_movement --runs 20 [--budget-ms 1500] [--check]

``--check`` exits non-zero when a p95 reaches the budget (1.5 s: the H-10-T11 acceptance).
"""

from __future__ import annotations

import statistics
import time
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.test import Client
from django.test.utils import override_settings

from numo9.accounts.models import User
from numo9.tenancy.models import Organisation

from .seed_sales_facts import ORG_NAME
from .time_rankings import percentile

#: (kind, path) — every window, stock-outs excluded, class and location filters, another sort,
#: a later page and the export of every row.
REQUESTS: tuple[tuple[str, str], ...] = (
    ("movement", "analytics/movement?window=30"),
    ("movement", "analytics/movement?window=90"),
    ("movement", "analytics/movement?window=180"),
    ("movement", "analytics/movement?window=365"),
    ("movement", "analytics/movement?window=90&exclude_stockouts=true"),
    ("movement", "analytics/movement?window=90&class=dead"),
    ("movement", "analytics/movement?window=180&sort=velocity&direction=asc&offset=100"),
    ("movement", "analytics/movement?window=365&q=SKU-01&sort=turnover"),
    ("export", "analytics/movement/export?window=365&type=csv"),
)


class Command(BaseCommand):
    help = "Time the movement & cover API on the seeded organisation (p95 per request kind)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--runs", type=int, default=20)
        parser.add_argument("--email", default="seed-analytics@numo9.test")
        parser.add_argument("--budget-ms", type=float, default=1500.0)
        parser.add_argument("--check", action="store_true")

    def handle(self, *args: Any, **options: Any) -> None:
        organisation = Organisation.objects.filter(name=ORG_NAME).order_by("pk").first()
        user = User.objects.filter(email=options["email"]).first()
        if organisation is None or user is None:
            raise CommandError("Run seed_sales_facts and seed_stock_movements first.")
        base = f"/api/v1/o/{organisation.public_id}/inventory/"
        client = Client()
        client.force_login(user)
        timings: dict[str, list[float]] = {}
        rows = 0
        with override_settings(ALLOWED_HOSTS=["*"]):
            for run in range(options["runs"] + 1):  # the first round warms the caches
                for kind, path in REQUESTS:
                    began = time.perf_counter()
                    response = client.get(base + path)
                    elapsed = (time.perf_counter() - began) * 1000
                    if response.status_code != 200:
                        raise CommandError(f"{path}: {response.status_code} {response.content!r}")
                    if kind == "movement" and not run:
                        rows = max(rows, int(response.json()["counts"]["all"]))
                    if run:
                        timings.setdefault(kind, []).append(elapsed)
        self.stdout.write(f"item × location rows analysed: {rows}")
        failed = False
        for kind, values in timings.items():
            p95 = percentile(values, 95)
            self.stdout.write(
                f"{kind:10} n={len(values):4}  p50={statistics.median(values):7.1f} ms  "
                f"p95={p95:7.1f} ms  max={max(values):7.1f} ms"
            )
            failed = failed or p95 >= options["budget_ms"]
        if options["check"] and failed:
            raise CommandError(f"p95 reached the {options['budget_ms']:.0f} ms budget")
