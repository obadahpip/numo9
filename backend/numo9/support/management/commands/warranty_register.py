"""``manage.py warranty_register`` — the warranty feature-adjustment register (T-05H-T35).

    python manage.py warranty_register list
    python manage.py warranty_register add --title "…" --module sales --schedule-a D-03 \\
        --requested-by "Profitex decision-maker"
    python manage.py warranty_register triage WA-3 --effort 2.5 --refines   # or --new-behaviour
    python manage.py warranty_register decide WA-3 --decision adjustment --by "GMA lead" \\
        --release 1.6.0 [--reason "…"]
    python manage.py warranty_register delivered WA-3 --release 1.6.0
    python manage.py warranty_register export --out register.csv   # the monthly export

Entries also open by themselves from the *Warranty feature adjustment* issue form (webhook).
The decision follows Agreement 12.3 / §11: ``triage`` shows what the rule points to; deciding
otherwise needs ``--reason``.
"""

from __future__ import annotations

import csv
import io
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.utils import timezone

from numo9.support import warranty
from numo9.support.models import WarrantyAdjustment


def _entry(ref: str) -> WarrantyAdjustment:
    text = ref.upper().removeprefix("WA-")
    found = WarrantyAdjustment.objects.filter(pk=int(text)).first() if text.isdigit() else None
    if found is None:
        raise CommandError(f"No register entry {ref}.")
    return found


class Command(BaseCommand):
    help = "List, add, triage, decide, deliver and export warranty adjustments (T-05H-T35)."

    def add_arguments(self, parser: CommandParser) -> None:
        sub = parser.add_subparsers(dest="action", required=True)
        sub.add_parser("list")
        add = sub.add_parser("add")
        add.add_argument("--title", required=True)
        add.add_argument("--module", required=True)
        add.add_argument("--schedule-a", required=True)
        add.add_argument("--requested-by", required=True)
        add.add_argument("--current", default="")
        add.add_argument("--wanted", default="")
        tri = sub.add_parser("triage")
        tri.add_argument("entry")
        tri.add_argument("--effort", required=True)
        tri.add_argument("--task-card", default="")
        kind = tri.add_mutually_exclusive_group(required=True)
        kind.add_argument("--refines", action="store_true")
        kind.add_argument("--new-behaviour", action="store_true")
        dec = sub.add_parser("decide")
        dec.add_argument("entry")
        dec.add_argument("--decision", required=True)
        dec.add_argument("--by", required=True)
        dec.add_argument("--reason", default="")
        dec.add_argument("--release", default="")
        done = sub.add_parser("delivered")
        done.add_argument("entry")
        done.add_argument("--release", default="")
        exp = sub.add_parser("export")
        exp.add_argument("--out")

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            getattr(self, f"_{options['action']}")(options)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from None

    def _show(self, entry: WarrantyAdjustment) -> None:
        proposed, why = warranty.proposal(entry)
        self.stdout.write(
            f"WA-{entry.pk}  {entry.title}  [{entry.module} / {entry.schedule_a_item}]  "
            f"{entry.decision} · {entry.status}  rule: {proposed} — {why}"
        )

    def _list(self, options: dict[str, Any]) -> None:
        for entry in WarrantyAdjustment.objects.order_by("pk"):
            self._show(entry)

    def _add(self, options: dict[str, Any]) -> None:
        entry = WarrantyAdjustment.objects.create(
            title=options["title"][:200],
            module=options["module"][:40],
            schedule_a_item=options["schedule_a"][:40],
            requested_by=options["requested_by"][:200],
            requested_on=timezone.localdate(),
            current_behaviour=options["current"],
            wanted_behaviour=options["wanted"],
        )
        self._show(entry)

    def _triage(self, options: dict[str, Any]) -> None:
        try:
            effort = Decimal(options["effort"])
            card = Decimal(options["task_card"]) if options["task_card"] else None
        except InvalidOperation:
            raise CommandError("--effort and --task-card are hours, e.g. 2.5.") from None
        entry = warranty.triage(
            _entry(options["entry"]),
            refines_existing=bool(options["refines"]),
            effort_hours=effort,
            task_card_hours=card,
        )
        self._show(entry)

    def _decide(self, options: dict[str, Any]) -> None:
        entry = warranty.decide(
            _entry(options["entry"]),
            options["decision"],
            decided_by=options["by"],
            reason=options["reason"],
            target_release=options["release"],
        )
        self._show(entry)

    def _delivered(self, options: dict[str, Any]) -> None:
        self._show(warranty.delivered(_entry(options["entry"]), release=options["release"]))

    def _export(self, options: dict[str, Any]) -> None:
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=list(warranty.EXPORT_COLUMNS))
        writer.writeheader()
        writer.writerows(warranty.export_rows())
        if options["out"]:
            Path(options["out"]).write_text(buffer.getvalue(), encoding="utf-8")
            self.stdout.write(f"Wrote {options['out']}")
        else:
            self.stdout.write(buffer.getvalue())
