"""``manage.py seed_sales_list --invoices 10000`` — an organisation with many invoices (D-09-T11).

Performance fixture for the invoices list and the sales overview (budget: p95 < 1 s on 10,000
invoices, ``tests/test_sales_list_performance.py``; load test ``tools/perf/k6/invoices-list.js``,
``make perf-invoices``): one organisation, "Sales Seed Studio Inc.", owned by ``--email`` (default
``seed-sales@numo9.test``), with ``--customers`` customers and ``--invoices`` invoices spread over
two years and every list tab — drafts, awaiting approval, approved, sent, partially paid (half
paid), paid, void, about a third of the open ones overdue. Posted invoices are entered as
**opening** invoices (``is_opening``: numbered, no journal of their own — what a conversion
brings in), so the fixture fills the list without posting ten thousand journals: it benchmarks
the list's query, not the posting engine. Re-running adds what is missing.

The owner gets an unusable password unless ``--password`` is given (then the email address is
verified so k6 can sign in). Dev and staging only: refuses with ``DEBUG`` off unless ``--force``.
"""

from __future__ import annotations

import datetime as dt
import time
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import connection, transaction

from numo9.accounts.models import User
from numo9.contacts.models import Contact
from numo9.sales.models import Invoice, InvoiceStatus
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember, OrganisationRole

ORG_NAME = "Sales Seed Studio Inc."
BATCH = 2_000
FIRST = ["Maple", "Cedar", "Érable", "Prairie", "Harbour", "Rideau", "Fraser", "Muskoka", "Côté"]
SECOND = ["Renovations", "Dental", "Bakery", "Logistics", "Design", "Café", "Studio", "Farms"]
#: Status by ``i % 20``: 3 drafts, 1 awaiting approval, 4 approved, 4 sent, 2 partially paid,
#: 5 paid, 1 void.
STATUSES = (
    [InvoiceStatus.DRAFT] * 3
    + [InvoiceStatus.AWAITING_APPROVAL]
    + [InvoiceStatus.APPROVED] * 4
    + [InvoiceStatus.SENT] * 4
    + [InvoiceStatus.PARTIALLY_PAID] * 2
    + [InvoiceStatus.PAID] * 5
    + [InvoiceStatus.VOID]
)
UNPOSTED = (InvoiceStatus.DRAFT, InvoiceStatus.AWAITING_APPROVAL)


def _invoice(organisation: Any, customer: Contact, i: int, today: dt.date) -> Invoice:
    status = STATUSES[i % len(STATUSES)]
    day = today - dt.timedelta(days=(i * 7) % 730)
    total = Decimal(100 + (i * 37) % 9_900).quantize(Decimal("0.01"))
    paid = {
        InvoiceStatus.PAID: total,
        InvoiceStatus.PARTIALLY_PAID: (total / 2).quantize(Decimal("0.01")),
    }
    posted = status not in UNPOSTED
    return Invoice(
        organisation=organisation,
        contact=customer,
        date=day,
        due_date=day + dt.timedelta(days=30),
        reference=f"PO-{i:06d}",
        number=f"SEED-{i:06d}" if posted else "",
        status=status,
        is_opening=posted,
        subtotal=(total / Decimal("1.13")).quantize(Decimal("0.01")),
        tax_total=total - (total / Decimal("1.13")).quantize(Decimal("0.01")),
        total=total,
        amount_paid=paid.get(status, Decimal("0.00")),
    )


class Command(BaseCommand):
    help = "Seed one organisation with many invoices across the list tabs (performance fixture)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--invoices", type=int, default=10_000)
        parser.add_argument("--customers", type=int, default=250)
        parser.add_argument("--email", default="seed-sales@numo9.test")
        parser.add_argument("--password", default="")
        parser.add_argument("--force", action="store_true", help="Run with DEBUG off")

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG and not options["force"]:
            raise CommandError("Dev and staging only: pass --force to seed with DEBUG off.")
        started = time.perf_counter()
        organisation = self._organisation(options["email"], options["password"])
        from numo9.contacts.models import organisation_today

        today = organisation_today(organisation)
        with org_context(organisation):
            customers = list(
                Contact.objects.filter(display_name__startswith="Seed ").order_by("pk")
            )
            for n in range(len(customers), options["customers"]):
                name = f"Seed {FIRST[n % len(FIRST)]} {SECOND[(n // len(FIRST)) % len(SECOND)]} {n}"
                customer = Contact(organisation=organisation, display_name=name, roles=["customer"])
                customer.save()
                customers.append(customer)
            have = Invoice.objects.filter(reference__startswith="PO-").count()
            total = options["invoices"]
            for start in range(have, total, BATCH):
                stop = min(total, start + BATCH)
                with transaction.atomic():
                    Invoice.objects.bulk_create(
                        _invoice(organisation, customers[i % len(customers)], i, today)
                        for i in range(start, stop)
                    )
                self.stdout.write(f"  {stop:,} / {total:,}")
        with connection.cursor() as cursor:
            cursor.execute("ANALYZE sales_invoice")
        self.stdout.write(
            f"{ORG_NAME} ({organisation.public_id}): {options['invoices']:,} invoices "
            f"in {time.perf_counter() - started:.0f} s"
        )

    def _organisation(self, email: str, password: str) -> Organisation:
        from allauth.account.models import EmailAddress

        organisation = Organisation.objects.filter(name=ORG_NAME).order_by("pk").first()
        if organisation is None:
            organisation = Organisation.objects.create(name=ORG_NAME, time_zone="America/Toronto")
        user = User.objects.filter(email=email).first()
        if user is None:
            user = User.objects.create_user(email, name="Sales Seed Owner")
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
