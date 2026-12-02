"""H-09-T12 — Python timing harness of the best-sellers rankings, for machines without k6:
the same requests as ``tools/perf/k6/sku-rankings.js`` against the seeded organisation
(``seed_sales_facts``), timed end to end through the API (Django test client signed in as the
seeded owner: middleware, permission, entitlement, ranking SQL, ABC, JSON) and reported as
p50 / p95 / max per request kind.

    python manage.py time_rankings --runs 30 [--budget-ms 1500] [--check]

``--check`` exits non-zero when a p95 reaches the budget (1.5 s: the H-09-T12 acceptance).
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

#: (kind, query) — every metric, the two-year range, filters, bottom N and the item tab.
REQUESTS: tuple[tuple[str, str], ...] = (
    ("rankings", "metric=revenue&preset=last_12_months"),
    ("rankings", "metric=qty&preset=ytd"),
    ("rankings", "metric=margin&preset=this_quarter"),
    ("rankings", "metric=margin_pct&preset=last_90_days"),
    ("rankings", "metric=revenue&from={two_years}&to={today}&limit=50"),
    ("rankings", "metric=revenue&preset=last_12_months&direction=bottom&limit=25"),
    ("rankings", "metric=margin&preset=last_12_months&item_type=tracked"),
)


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, round(pct / 100 * len(ordered) + 0.5) - 1))
    return ordered[index]


class Command(BaseCommand):
    help = "Time the best-sellers API on the seeded organisation (p95 per request kind)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--runs", type=int, default=30)
        parser.add_argument("--email", default="seed-analytics@numo9.test")
        parser.add_argument("--budget-ms", type=float, default=1500.0)
        parser.add_argument("--check", action="store_true")

    def handle(self, *args: Any, **options: Any) -> None:
        import datetime as dt

        organisation = Organisation.objects.filter(name=ORG_NAME).order_by("pk").first()
        user = User.objects.filter(email=options["email"]).first()
        if organisation is None or user is None:
            raise CommandError("Run seed_sales_facts first.")
        today = dt.date.today()
        two_years = today - dt.timedelta(days=729)
        base = f"/api/v1/o/{organisation.public_id}/inventory"
        client = Client()
        client.force_login(user)
        timings: dict[str, list[float]] = {}
        with override_settings(ALLOWED_HOSTS=["*"]):
            item = None
            for run in range(options["runs"] + 1):  # the first round warms the caches
                for kind, query in REQUESTS:
                    url = f"{base}/analytics/rankings?" + query.format(
                        two_years=two_years.isoformat(), today=today.isoformat()
                    )
                    began = time.perf_counter()
                    response = client.get(url)
                    elapsed = (time.perf_counter() - began) * 1000
                    if response.status_code != 200:
                        raise CommandError(f"{url}: {response.status_code} {response.content!r}")
                    if item is None and response.json()["rows"]:
                        item = response.json()["rows"][0]["item"]["id"]
                    if run:
                        timings.setdefault(kind, []).append(elapsed)
                if item is not None:
                    began = time.perf_counter()
                    response = client.get(f"{base}/items/{item}/analytics")
                    elapsed = (time.perf_counter() - began) * 1000
                    if response.status_code != 200:
                        raise CommandError(f"item analytics: {response.status_code}")
                    if run:
                        timings.setdefault("item_analytics", []).append(elapsed)
        failed = False
        for kind, values in timings.items():
            p95 = percentile(values, 95)
            self.stdout.write(
                f"{kind:16} n={len(values):4}  p50={statistics.median(values):7.1f} ms  "
                f"p95={p95:7.1f} ms  max={max(values):7.1f} ms"
            )
            failed = failed or p95 >= options["budget_ms"]
        if options["check"] and failed:
            raise CommandError(f"p95 reached the {options['budget_ms']:.0f} ms budget")
