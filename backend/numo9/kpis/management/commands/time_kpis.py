"""H-13-T13 — Python timing harness of the KPI APIs, for machines without k6: the same requests as
``tools/perf/k6/kpi-dashboard.js`` against the seeded organisation (``seed_sales_facts`` +
``seed_stock_movements`` + ``seed_kpi_books``), timed end to end through the API (Django test
client signed in as the seeded owner: middleware, permission, the group's entitlement, the data
version, every data source, the Formula Registry, thresholds, trend periods, JSON) and reported as
p50 / p95 / max per request kind — **cold** (the KPI cache emptied before each request: every
period evaluated from the ledger, facts and snapshots) and **warm** (the per-period cache).

    python manage.py time_kpis --runs 10 [--budget-ms 1500] [--check]

``--check`` exits non-zero when a cold or warm p95 of the grid reaches the budget (1.5 s: the
H-13-T13 acceptance "full KPI grid < 1.5 s on the large fixture").
"""

from __future__ import annotations

import statistics
import time
from typing import Any

from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.test import Client
from django.test.utils import override_settings

from numo9.accounts.models import User
from numo9.tenancy.models import Organisation

from .seed_kpi_books import ORG_NAME

#: (kind, path) — the screen's default grid (quarter, previous period, 6-period trend), a year to
#: date against last year, the last 12 months, one KPI's detail (12-period trend) and the export.
REQUESTS: tuple[tuple[str, str], ...] = (
    ("grid", "?group=inventory&preset=this_quarter&compare=previous&trend=6"),
    ("grid", "?group=inventory&preset=ytd&compare=prior_year&trend=6"),
    ("grid", "?group=inventory&preset=last_12_months&compare=previous&trend=6"),
    ("detail", "/kpi.inventory.gross_margin_pct/detail?preset=this_month&compare=previous"),
    ("export", "/export?group=inventory&preset=last_quarter&compare=previous&type=xlsx"),
)


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, round(pct / 100 * len(ordered) + 0.5) - 1))
    return ordered[index]


def _clear_kpi_cache() -> None:
    try:
        cache.delete_pattern("*kpis:period:*")  # type: ignore[attr-defined]  # django-redis
    except AttributeError:
        cache.clear()


class Command(BaseCommand):
    help = "Time the KPI APIs on the seeded organisation (cold and warm p95 per request kind)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--runs", type=int, default=10)
        parser.add_argument("--email", default="seed-analytics@numo9.test")
        parser.add_argument("--budget-ms", type=float, default=1500.0)
        parser.add_argument("--check", action="store_true")

    def handle(self, *args: Any, **options: Any) -> None:
        organisation = Organisation.objects.filter(name=ORG_NAME).order_by("pk").first()
        user = User.objects.filter(email=options["email"]).first()
        if organisation is None or user is None:
            raise CommandError("Run seed_sales_facts, seed_stock_movements and seed_kpi_books.")
        base = f"/api/v1/o/{organisation.public_id}/analytics/kpis"
        client = Client()
        client.force_login(user)
        timings: dict[str, list[float]] = {}
        values = 0
        with override_settings(ALLOWED_HOSTS=["*"]):
            for run in range(options["runs"] + 1):  # the first round builds snapshots, warms
                for kind, path in REQUESTS:
                    for temperature in ("cold", "warm"):  # warm: the same request again
                        if temperature == "cold":
                            _clear_kpi_cache()
                        began = time.perf_counter()
                        response = client.get(base + path)
                        elapsed = (time.perf_counter() - began) * 1000
                        if response.status_code != 200:
                            raise CommandError(
                                f"{path}: {response.status_code} {response.content!r}"
                            )
                        if kind == "grid" and not run:
                            body = response.json()
                            values = max(values, sum(k["value"] is not None for k in body["kpis"]))
                        if run:
                            timings.setdefault(f"{kind} {temperature}", []).append(elapsed)
        self.stdout.write(f"KPIs with a value in the grid: {values} of 9")
        failed = False
        for kind, found in sorted(timings.items()):
            p95 = percentile(found, 95)
            self.stdout.write(
                f"{kind:12} n={len(found):4}  p50={statistics.median(found):7.1f} ms  "
                f"p95={p95:7.1f} ms  max={max(found):7.1f} ms"
            )
            failed = failed or (kind.startswith("grid") and p95 >= options["budget_ms"])
        if options["check"] and failed:
            raise CommandError(f"grid p95 reached the {options['budget_ms']:.0f} ms budget")
