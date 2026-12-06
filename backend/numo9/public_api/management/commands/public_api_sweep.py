"""``manage.py public_api_sweep`` — tenant sweep of the public API (W-01-T08).

One line per route and credential; exit code 1 on any leak or unreachable route. See
``numo9.public_api.sweep``.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.public_api.sweep import run_public_sweep


class Command(BaseCommand):
    help = "Call every public API route with Org 2's credentials and Org 1's ids; expect 404."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--urlconf", help="URLconf module to sweep (default: ROOT_URLCONF)")

    def handle(self, *args: Any, **options: Any) -> None:
        results = run_public_sweep(options["urlconf"])
        width = max((len(r.route) for r in results), default=10)
        for r in results:
            mark = "OK  " if r.ok else "FAIL"
            statuses = " ".join(f"{k}={v}" for k, v in r.statuses.items())
            self.stdout.write(f"{mark} {r.credential:<7} /{r.route:<{width}} {statuses}".rstrip())
            for problem in r.problems:
                self.stdout.write(f"       - {problem}")
        failures = [r for r in results if not r.ok]
        routes = len({r.route for r in results})
        self.stdout.write(
            f"\npublic_api_sweep: {routes} routes × 2 credentials — {len(failures)} failing"
        )
        if failures:
            raise CommandError(f"{len(failures)} public route check(s) failed the sweep")
