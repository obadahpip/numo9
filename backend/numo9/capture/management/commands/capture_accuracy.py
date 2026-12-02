"""``manage.py capture_accuracy`` — field accuracy of the extraction over the labelled fixture set
(E-05-T18). Fails (exit 1) below ``--min`` (default 0.80).

    python manage.py capture_accuracy                       # on-server engine, summary + JSON
    python manage.py capture_accuracy --markdown ../docs/reference/capture-accuracy.md
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.capture import providers
from numo9.capture.accuracy import measure, report_markdown

DEFAULT_FOLDER = Path(__file__).resolve().parents[4] / "tests" / "fixtures" / "capture"


class Command(BaseCommand):
    help = "Measure the capture field accuracy over the labelled fixture set (E-05-T18)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--folder", type=Path, default=DEFAULT_FOLDER)
        parser.add_argument("--provider", default=providers.ONSERVER)
        parser.add_argument("--min", type=float, default=0.80, dest="minimum")
        parser.add_argument("--markdown", type=Path, help="write the report here")
        parser.add_argument("--json", action="store_true", help="print the JSON result")

    def handle(self, *args: Any, **options: Any) -> None:
        provider = providers.get(options["provider"])
        result = measure(options["folder"], provider)
        rate = result.overall.rate
        self.stdout.write(
            f"{result.documents} documents, {result.overall.right}/{result.overall.total} fields "
            f"right: {rate * 100:.1f} % (wrong fields not shown High: "
            f"{result.wrong_flagged * 100:.1f} %) in {result.seconds:.0f} s"
        )
        if options["json"]:
            self.stdout.write(json.dumps(result.as_json(), indent=1, sort_keys=True))
        if options["markdown"]:
            options["markdown"].write_text(
                report_markdown(result, provider=provider.key, date=dt.date.today().isoformat()),
                encoding="utf-8",
            )
        if rate < options["minimum"]:
            raise CommandError(f"Field accuracy {rate:.1%} is below {options['minimum']:.0%}.")
