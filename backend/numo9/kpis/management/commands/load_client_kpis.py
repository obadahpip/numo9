"""H-13-T11 — load the client's KPI formulas as approved versions of the ``kpi.*`` formula keys.

    python manage.py load_client_kpis tests/fixtures/analytics/client_kpis.yaml \\
        --author ana@practice.ca --approver sam@practice.ca              # platform versions
    python manage.py load_client_kpis client_kpis.yaml --author … --organisation <public id>
    python manage.py load_client_kpis client_kpis.yaml --author … --dry-run   # check only

Reads and checks the file (``numo9.kpis.client_formulas.read_material``), refuses while
``material.status`` is ``not_yet_received``, then creates one validated draft per client formula
(source note "Client formula — <document, page>") and — with ``--approver``, a different person —
approves it, all in one transaction. Without ``--approver`` the drafts wait for a second person in
the formula admin. The checklist is in ``docs/analytics/client-kpis.md`` § Loading procedure.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from numo9.kpis.client_formulas import MaterialInvalid, MaterialNotReceived, load, read_material


class _DryRun(Exception):
    pass


def _user(email: str | None, option: str) -> Any:
    from numo9.accounts.models import User

    if not email:
        return None
    found = User.objects.filter(email__iexact=email).first()
    if found is None:
        raise CommandError(f"--{option}: no user with the email {email}")
    return found


class Command(BaseCommand):
    help = "Load the client's KPI formulas as approved Formula Registry versions (H-13-T11)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("file", help="The client KPI fixture file (YAML)")
        parser.add_argument("--author", required=True, help="Email of the person loading them")
        parser.add_argument("--approver", help="Email of the approver (another person)")
        parser.add_argument("--organisation", help="Public id: versions for one organisation")
        parser.add_argument("--practice", help="Public id: versions for one practice")
        parser.add_argument("--dry-run", action="store_true", help="Check and roll back")

    def handle(self, *args: Any, **options: Any) -> None:
        from numo9.tenancy.models import Organisation, Practice

        try:
            material = read_material(options["file"])
        except FileNotFoundError:
            raise CommandError(f"No such file: {options['file']}") from None
        except MaterialInvalid as error:
            raise CommandError("The file is invalid:\n- " + "\n- ".join(error.problems)) from None
        author = _user(options["author"], "author")
        approver = _user(options.get("approver"), "approver")
        organisation = practice = None
        if options.get("organisation"):
            organisation = Organisation.objects.filter(public_id=options["organisation"]).first()
            if organisation is None:
                raise CommandError("--organisation: no such organisation")
        if options.get("practice"):
            practice = Practice.objects.filter(public_id=options["practice"]).first()
            if practice is None:
                raise CommandError("--practice: no such practice")
        try:
            with transaction.atomic():
                result = load(
                    material, author, approver, organisation=organisation, practice=practice
                )
                for formula in result.created:
                    state = "approved" if formula in result.approved else "draft"
                    self.stdout.write(
                        f"{formula.key} v{formula.version} ({formula.scope}) {state}: "
                        f"{formula.expression}"
                    )
                if options["dry_run"]:
                    raise _DryRun
        except MaterialNotReceived as error:
            raise CommandError(str(error)) from None
        except _DryRun:
            self.stdout.write(f"Dry run: {len(result.created)} formula(s) checked, nothing saved.")
            return
        except Exception as error:  # a registry refusal (validation, self-approval)
            messages = getattr(error, "messages", None) or [str(error)]
            raise CommandError("Nothing was loaded: " + "; ".join(messages)) from None
        pending = len(result.created) - len(result.approved)
        self.stdout.write(
            f"{len(result.created)} client formula(s) loaded, {len(result.approved)} approved"
            + (f", {pending} waiting for a second person's approval." if pending else ".")
        )
