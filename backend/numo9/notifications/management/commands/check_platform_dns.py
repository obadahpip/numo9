"""``manage.py check_platform_dns`` — the platform domain's published DNS against the plan
(Q-04-T03 / T10); see numo9.notifications.platform_dns."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.notifications import platform_dns

DEFAULT_PLAN = Path(settings.BASE_DIR).parent / "infra" / "dns" / "zone.toml"


class Command(BaseCommand):
    help = "Look up the platform domain's records and compare them with infra/dns/zone.toml."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
        parser.add_argument("--values", type=Path, help='TOML: PLACEHOLDER = "value"')
        parser.add_argument(
            "--only", action="append", choices=sorted(platform_dns.GROUPS), default=[]
        )
        parser.add_argument(
            "--allow-skipped", action="store_true", help="do not fail on unknown placeholders"
        )

    def handle(self, *args: Any, **options: Any) -> None:
        values: dict[str, str] = {}
        if options["values"]:
            raw = tomllib.loads(Path(options["values"]).read_text(encoding="utf-8"))
            values = {k: str(v) for k, v in raw.items()}
        results = platform_dns.check(options["plan"], values=values, kinds=options["only"])
        bad = 0
        for result in results:
            line = f"{result.status:<8} {result.name} {result.type} {result.expected}"
            if result.status == "wrong":
                line += f"  (found: {' | '.join(result.found)})"
            failed = result.status in ("missing", "wrong") or (
                result.status == "skipped" and not options["allow_skipped"]
            )
            bad += failed
            self.stdout.write(self.style.ERROR(line) if failed else line)
        if bad:
            raise CommandError(f"{bad} record(s) not as planned.")
        self.stdout.write(self.style.SUCCESS(f"{len(results)} record(s) as planned."))
