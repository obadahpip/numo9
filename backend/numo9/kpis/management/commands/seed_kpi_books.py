"""H-13-T13 — the performance fixture of the KPI grid: the analytics seed organisation's ledger.

    python manage.py seed_sales_facts --lines 100000 --password "$SEED_PASSWORD"   # H-09-T12
    python manage.py seed_stock_movements                                          # H-10-T11
    python manage.py seed_kpi_books

The two earlier seeds write the sales facts (100,000 lines over 2 years), the stock movements and
~320,000 daily snapshots of "Analytics Seed Supply Co." — every inventory source of the KPIs. They
bypass the posting engine, so this command gives the organisation the **ledger** the profit-and-loss
sources read: the Ontario chart when it has none, then per week of the facts' 2 years one sales
entry (revenue = the week's fact revenue, cost of sales = the week's fact COGS, through
``post_journal``), a monthly rent of 6,000.00 and a weekly freight-out of 2 % of revenue; rent and
the amortization group are mapped as fixed costs, freight as a variable cost. Idempotent: an
organisation whose cost accounts are already mapped is left as it is. Dev and staging only:
refuses with ``DEBUG`` off unless ``--force``.
"""

from __future__ import annotations

import datetime as dt
import time
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction
from django.db.models import Sum

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

ORG_NAME = "Analytics Seed Supply Co."
WEEKS = 105
RENT = Decimal("6000.00")
FREIGHT_RATE = Decimal("0.02")
CENT = Decimal("0.01")


def _account(organisation: Any, code: str, name: str, subtype: str) -> Any:
    from numo9.ledger.models import SUBTYPE_TYPE, Account

    found = Account.objects.filter(code=code).first()
    if found is not None:
        return found
    made = Account(
        organisation=organisation,
        code=code,
        name_i18n={"en-ca": name},
        type=SUBTYPE_TYPE[subtype],
        subtype=subtype,
    )
    made.save()
    return made


class Command(BaseCommand):
    help = "Post the ledger of the analytics seed organisation for the KPI grid (H-13-T13)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--force", action="store_true", help="Run with DEBUG off")
        parser.add_argument("--weeks", type=int, default=WEEKS)

    def handle(self, *args: Any, **options: Any) -> None:
        from numo9.inventory.analytics_models import SalesItemFact
        from numo9.ledger.models import Account, JournalType
        from numo9.ledger.services import post_journal
        from numo9.ledger.template import load_template
        from numo9.ledger.validation import JournalSpec, LineSpec

        from ...models import KpiCostAccount

        if not settings.DEBUG and not options["force"]:
            raise CommandError("Seeding is for dev and staging: pass --force to run anyway.")
        organisation = Organisation.objects.filter(name=ORG_NAME).order_by("pk").first()
        if organisation is None:
            raise CommandError("Run seed_sales_facts and seed_stock_movements first.")
        started = time.monotonic()
        with org_context(organisation):
            if KpiCostAccount.objects.filter(deleted_at__isnull=True).exists():
                self.stdout.write(f"{ORG_NAME}: KPI books already seeded — nothing to do.")
                return
            with transaction.atomic():
                if not Account.objects.exists():
                    load_template(organisation, "ON")
                ar = _account(organisation, "1295", "Trade receivables (seed)", "current_asset")
                stock = _account(organisation, "1395", "Inventory (seed)", "inventory")
                sales = _account(organisation, "4095", "Sales (seed)", "revenue")
                cogs = _account(organisation, "5095", "Cost of goods sold (seed)", "cost_of_sales")
                rent = _account(organisation, "6295", "Rent (seed)", "operating_expense")
                freight = _account(organisation, "6395", "Freight out (seed)", "operating_expense")
                end = dt.date.today()
                start = end - dt.timedelta(days=7 * options["weeks"])
                posted = 0
                for week in range(options["weeks"]):
                    first = start + dt.timedelta(days=7 * week)
                    last = first + dt.timedelta(days=6)
                    found = SalesItemFact._base_manager.filter(
                        organisation_id=organisation.pk, date__gte=first, date__lte=last
                    ).aggregate(revenue=Sum("revenue_base"), cogs=Sum("cogs_base"))
                    revenue = Decimal(found["revenue"] or 0).quantize(CENT)
                    cost = Decimal(found["cogs"] or 0).quantize(CENT)
                    lines = []
                    if revenue > 0:
                        lines += [LineSpec(ar, debit=revenue), LineSpec(sales, credit=revenue)]
                    if cost > 0:
                        lines += [LineSpec(cogs, debit=cost), LineSpec(stock, credit=cost)]
                    if lines:
                        post_journal(
                            JournalSpec(date=last, lines=lines, type=JournalType.SALES),
                            organisation=organisation,
                            user=None,
                        )
                        posted += 1
                    carriage = (revenue * FREIGHT_RATE).quantize(CENT)
                    expenses = [(freight, carriage)] if carriage > 0 else []
                    if last.month != (last + dt.timedelta(days=7)).month:
                        expenses.append((rent, RENT))
                    for account, amount in expenses:
                        post_journal(
                            JournalSpec(
                                date=last,
                                lines=[
                                    LineSpec(account, debit=amount),
                                    LineSpec(ar, credit=amount),
                                ],
                                type=JournalType.ADJUSTMENT,
                            ),
                            organisation=organisation,
                            user=None,
                        )
                        posted += 1
                for kind, account, subtype in (
                    ("fixed", rent, ""),
                    ("fixed", None, "amortisation"),
                    ("variable", freight, ""),
                ):
                    KpiCostAccount(
                        organisation=organisation, kind=kind, account=account, subtype=subtype
                    ).save()
        self.stdout.write(
            f"{ORG_NAME}: {posted} journals posted over {options['weeks']} weeks, cost accounts "
            f"mapped, in {time.monotonic() - started:.1f} s."
        )
