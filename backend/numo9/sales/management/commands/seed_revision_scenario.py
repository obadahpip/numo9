"""``manage.py seed_revision_scenario <org> [--user EMAIL] [--customer NAME]`` (D-03b-T24).

The golden revision scenario (``numo9.sales.golden``) in the organisation (public id): invoice
101 at 1,130.00 to an Ontario customer, revised to 101-1 at 1,017.00 — the exit demo of D-03b.
The customer is the one named (default: the first active customer), saving as the user
(default: the organisation's first owner).
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.accounts.models import User
from numo9.contacts.models import Contact
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember

from ...golden import build_revision_golden


class Command(BaseCommand):
    help = "Create invoice 101 at 1,130.00 and revise it to 101-1 at 1,017.00."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("organisation", help="Public id of the organisation")
        parser.add_argument("--user", help="Email of the person saving (default: an owner)")
        parser.add_argument("--customer", help="Display name of the customer")

    def handle(self, *args: Any, **options: Any) -> None:
        organisation = Organisation.objects.filter(public_id=options["organisation"]).first()
        if organisation is None:
            raise CommandError("There's no organisation with this public id.")
        if options.get("user"):
            user = User.objects.filter(email=options["user"]).first()
        else:
            owner = (
                OrganisationMember.objects.filter(organisation=organisation, role="owner")
                .order_by("pk")
                .first()
            )
            user = owner.user if owner else None
        if user is None:
            raise CommandError("No user to save the invoice: pass --user.")
        with org_context(organisation):
            customers = Contact.objects.filter(roles__contains=["customer"]).order_by("pk")
            if options.get("customer"):
                customers = customers.filter(display_name=options["customer"])
            customer = customers.first()
        if customer is None:
            raise CommandError("No customer for the invoice: create one or pass --customer.")
        scenario = build_revision_golden(organisation, user, customer)
        self.stdout.write(
            f"Invoice {scenario.original.number_display} ({scenario.original.total}) revised to "
            f"{scenario.revision.number_display} ({scenario.revision.total})."
        )
