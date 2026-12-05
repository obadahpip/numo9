"""``manage.py load_formula`` — load a client's formula as a new approved version (H-11-T14).

The formula comes from a YAML file (the ``formula:`` block of
``tests/fixtures/inventory/eoq/client_example.yaml`` or a file of the same shape)::

    formula:
      key: inventory.eoq
      name: Client EOQ
      expression: sqrt(2*D*S/H)
      inputs: [{name: D, label: Annual demand, unit: units/year, min: "0", sample: "1200"}, …]
      output_unit: units/order
      effective_from: "2026-11-12"
      source_note: Client EOQ memo, Agreement 9.1(b)

    python manage.py load_formula client_example.yaml --author ops@numo9.ca \\
        --approver lead@numo9.ca [--practice <public id> | --organisation <public id>] [--draft]

Creates a draft (validated: schema, unknown variables, dry run on the samples) at platform scope,
or for the practice / organisation given, written by ``--author``, then approves it by
``--approver`` (a different person — the registry refuses self-approval). ``--draft`` stops after
the draft (approve it in Settings → Formula Registry). Both steps are audited.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import yaml
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from numo9.formulas import services


class Command(BaseCommand):
    help = "Load a formula from YAML as a new version and approve it (author != approver)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("file", help="YAML file with a formula: block")
        parser.add_argument("--author", required=True, help="Email of the person who wrote it")
        parser.add_argument("--approver", help="Email of the person approving it (not the author)")
        parser.add_argument("--practice", help="Public id of the practice owning the version")
        parser.add_argument("--organisation", help="Public id of the organisation owning it")
        parser.add_argument("--draft", action="store_true", help="Create the draft only")

    def handle(self, *args: Any, **options: Any) -> None:
        from numo9.accounts.models import User
        from numo9.tenancy.models import Organisation, Practice

        data = yaml.safe_load(Path(options["file"]).read_text(encoding="utf-8")) or {}
        spec = data.get("formula") or {}
        if not spec.get("expression"):
            raise CommandError("The file has no formula.expression (client material missing?).")

        def person(email: str | None) -> Any:
            found = User.objects.filter(email__iexact=email or "").first()
            if found is None:
                raise CommandError(f"No user with the email {email!r}.")
            return found

        author = person(options["author"])
        owner: dict[str, Any] = {}
        if options.get("practice"):
            owner["practice"] = Practice.objects.get(public_id=options["practice"])
        if options.get("organisation"):
            owner["organisation"] = Organisation.objects.get(public_id=options["organisation"])
        try:
            with transaction.atomic():  # a refused approval leaves no draft behind
                draft = self._load(spec, author, owner, options, person)
        except ValidationError as error:
            raise CommandError("; ".join(error.messages)) from None
        if options["draft"]:
            self.stdout.write(f"Draft {draft.label} ({draft.scope}) created.")
        else:
            self.stdout.write(f"{draft.label} approved, effective {draft.effective_from}.")

    def _load(
        self, spec: dict[str, Any], author: Any, owner: dict[str, Any], options: Any, person: Any
    ) -> Any:
        draft = services.create_draft(
            key=str(spec["key"]),
            name=str(spec.get("name") or spec["key"]),
            description=str(spec.get("description") or ""),
            expression=str(spec["expression"]),
            inputs=spec.get("inputs") or [],
            output_unit=str(spec.get("output_unit") or ""),
            effective_from=dt.date.fromisoformat(str(spec["effective_from"])),
            source_note=str(spec.get("source_note") or ""),
            user=author,
            **owner,
        )
        if not options["draft"]:
            services.approve(draft, person(options.get("approver")))
        return draft
