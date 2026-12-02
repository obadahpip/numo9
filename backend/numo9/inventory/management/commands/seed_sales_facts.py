"""H-09-T12 — the performance fixture of the best-sellers rankings: one organisation with 500
items (400 tracked in 10 categories, 100 services), 2 locations, 50 customers (10 on a price
list) and **100,000 sales-fact lines over the last 2 years**, and an owner k6 can sign in as.

    python manage.py seed_sales_facts --lines 100000 --password "$SEED_PASSWORD"

The rankings read the ``SalesItemFact`` snapshot (H-09-T03), so the fixture writes the snapshot
itself with ``generate_series`` (98 % invoice lines, 2 % credit-note lines, quantities 1–20,
prices by item, COGS 60 % of revenue for tracked items and none for services), then marks it
built (``SalesFactState``) and analyses the table — what the nightly rebuild leaves behind. The
fact builder's own correctness is proven by its tie-out and property tests (H-09-T04, T13).
Idempotent: an organisation that already has its facts is left as it is. Dev and staging only:
refuses with ``DEBUG`` off unless ``--force``.
"""

from __future__ import annotations

import time
from typing import Any

from allauth.account.models import EmailAddress
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import connection, transaction
from django.utils import timezone

from numo9.accounts.models import User
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember, OrganisationRole

ORG_NAME = "Analytics Seed Supply Co."
ITEMS = 500
SERVICE_EVERY = 5  # every 5th item is a service (no cost)
CUSTOMERS = 50
DAYS = 730

INSERT_FACTS = """
INSERT INTO inventory_salesitemfact (organisation_id, created_at, updated_at, date, kind, item_id,
    location_id, customer_id, category_id, price_list_id, item_type, qty_base, revenue_base,
    cogs_base, document_type, document_id, revision_id, line_id, document_number)
SELECT %(org)s, now(), now(), CURRENT_DATE - %(days)s + 1 + (n %% %(days)s)::int,
       CASE WHEN credit THEN 'credit_note' ELSE 'invoice' END,
       (%(items)s::bigint[])[i],
       CASE WHEN service THEN NULL ELSE (%(locations)s::bigint[])[(1 + n %% 2)::int] END,
       (%(customers)s::bigint[])[c], (%(categories)s::bigint[])[1 + i %% 10],
       CASE WHEN c <= 10 THEN %(price_list)s END,
       CASE WHEN service THEN 'service' ELSE 'tracked' END,
       sign * qty, sign * qty * price,
       CASE WHEN service THEN 0 ELSE round(sign * qty * price * 0.6, 2) END,
       CASE WHEN credit THEN 'sales.credit_note' ELSE 'sales.invoice' END,
       md5(%(seed)s || 'd' || (n / 5))::uuid, md5(%(seed)s || 'r' || (n / 5))::uuid,
       md5(%(seed)s || 'l' || n)::uuid, 'SEED-' || (n / 5)
FROM generate_series(1::bigint, %(lines)s) AS n
CROSS JOIN LATERAL (
    SELECT (1 + ((n * 7919) %% %(item_count)s))::int AS i,
           (1 + ((n * 104729) %% %(customer_count)s))::int AS c,
           n %% 50 = 0 AS credit
) pick
CROSS JOIN LATERAL (
    SELECT pick.i %% %(service_every)s = 0 AS service,
           (1 + (n * 13) %% 20)::numeric AS qty,
           (5 + pick.i %% 200)::numeric AS price,
           CASE WHEN pick.credit THEN -1 ELSE 1 END AS sign
) figures
"""


class Command(BaseCommand):
    help = "Seed one organisation with 100,000 sales-fact lines (best-sellers performance fixture)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--lines", type=int, default=100_000)
        parser.add_argument("--email", default="seed-analytics@numo9.test")
        parser.add_argument("--password", default="")
        parser.add_argument("--force", action="store_true", help="Run with DEBUG off")

    def handle(self, *args: Any, **options: Any) -> None:
        from numo9.contacts.models import Contact
        from numo9.items.models import ContactPriceList, Item, ItemCategory, ItemType, PriceList

        from ...analytics_models import SalesFactState, SalesItemFact
        from ...models import Location

        if not settings.DEBUG and not options["force"]:
            raise CommandError("Dev and staging only: pass --force to seed with DEBUG off.")
        if connection.vendor != "postgresql":
            raise CommandError("PostgreSQL only.")
        started = time.perf_counter()
        organisation = self._organisation(options["email"], options["password"])
        with org_context(organisation):
            if SalesItemFact.objects.exists():
                self.stdout.write(f"{ORG_NAME} ({organisation.public_id}): already seeded")
                return
            with transaction.atomic():
                categories = []
                for n in range(10):
                    category = ItemCategory(organisation=organisation, name=f"Seed category {n}")
                    category.save()
                    categories.append(category.pk)
                items = []
                for n in range(1, ITEMS + 1):
                    service = n % SERVICE_EVERY == 0
                    item = Item(
                        organisation=organisation,
                        code=f"SKU-{n:04d}",
                        name=f"Seed {'service' if service else 'product'} {n}",
                        type=ItemType.SERVICE if service else ItemType.TRACKED,
                    )
                    item.save()
                    items.append(item.pk)
                locations = []
                for code in ("TOR", "MTL"):
                    place = Location(organisation=organisation, code=code, name=f"Seed {code}")
                    place.save()
                    locations.append(place.pk)
                wholesale = PriceList(organisation=organisation, name="Seed wholesale")
                wholesale.save()
                customers = []
                for n in range(1, CUSTOMERS + 1):
                    customer = Contact(
                        organisation=organisation,
                        display_name=f"Seed customer {n:02d}",
                        roles=["customer"],
                    )
                    customer.save()
                    customers.append(customer.pk)
                    if n <= 10:
                        ContactPriceList(
                            organisation=organisation, contact=customer, price_list=wholesale
                        ).save()
                params: dict[str, Any] = {
                    "org": organisation.pk,
                    "seed": f"facts-seed-{organisation.pk}-",
                    "lines": options["lines"],
                    "days": DAYS,
                    "items": items,
                    "item_count": len(items),
                    "service_every": SERVICE_EVERY,
                    "customers": customers,
                    "customer_count": len(customers),
                    "categories": categories,
                    "locations": locations,
                    "price_list": wholesale.pk,
                }
                with connection.cursor() as cursor:
                    cursor.execute(INSERT_FACTS, params)
                SalesFactState._base_manager.update_or_create(
                    organisation=organisation,
                    defaults={"built_at": timezone.now(), "rows": options["lines"]},
                )
        with connection.cursor() as cursor:
            cursor.execute("ANALYZE inventory_salesitemfact")
        self.stdout.write(
            f"{ORG_NAME} ({organisation.public_id}): {options['lines']:,} fact lines, "
            f"{ITEMS} items, {DAYS} days in {time.perf_counter() - started:.0f} s"
        )

    def _organisation(self, email: str, password: str) -> Organisation:
        organisation = Organisation.objects.filter(name=ORG_NAME).order_by("pk").first()
        if organisation is None:
            organisation = Organisation.objects.create(name=ORG_NAME)
        user = User.objects.filter(email=email).first()
        if user is None:
            user = User.objects.create_user(email, name="Analytics Seed Owner")
        if password:
            user.set_password(password)
            user.save(update_fields=["password"])
            EmailAddress.objects.update_or_create(
                user=user, email=email, defaults={"verified": True, "primary": True}
            )
        OrganisationMember.objects.get_or_create(
            organisation=organisation, user=user, defaults={"role": OrganisationRole.OWNER}
        )
        return organisation
