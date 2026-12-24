"""Demo documents (seed v3): the receivables and payables of a demo are **real invoices and
bills**, never balances typed into the opening journal.

The opening journal of seed v2 carried 18,640.00 of receivables, 12,480.00 of payables and
62,300.00 of inventory with no invoice, bill or stock movement behind them: the dashboard showed
overdue invoices the invoice list did not have, and the nightly integrity checks (AR = open
invoice revisions, inventory GL = valuation) failed in every demo. From v3 the opening journal
holds neither, and ``add_documents`` builds the ``documents`` section of the seed through the
sales and purchases services — every document posts its own journal, takes its own number and
is dated **relative to today** (``days_ago``), so a demo always has overdue, due-soon and
current-month items.

Documents are created in each demo after it is cloned (and again after a reset), not in the
template: a document and its journal point at each other, which a table copy can't keep. They
are therefore not part of the pristine hash (``cloning.pristine_hash`` is taken first).
"""

from __future__ import annotations

import datetime as dt
import logging
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .seeders import SEED_VERSION, load_seed

logger = logging.getLogger("numo9.demo.documents")

SALES_TAX = "sales.ON.standard"
PURCHASE_TAX = "purchase.ON.standard"


def _contacts(organisation: Organisation, seed: dict[str, Any]) -> dict[str, Any]:
    """Seed contact key → the organisation's contact (matched by its seeded name)."""
    from numo9.contacts.models import Contact

    by_name = {c.display_name: c for c in Contact.objects.filter(deleted_at__isnull=True)}
    return {
        row["key"]: by_name[row["display_name"]]
        for row in seed.get("contacts", [])
        if row["display_name"] in by_name
    }


def _account(code: str | None, **fallback: Any) -> Any:
    from numo9.ledger.models import Account

    found = Account.objects.filter(code=code).first() if code else None
    return found or Account.objects.filter(**fallback).order_by("code").first()


def _invoice(organisation: Organisation, row: dict[str, Any], contact: Any, today: dt.date) -> Any:
    from numo9.sales.models import Invoice, InvoiceLine
    from numo9.sales.posting import approve, recalculate
    from numo9.tax.resolver import code_for

    day = today - dt.timedelta(days=int(row["days_ago"]))
    with org_context(organisation):
        invoice = Invoice(
            organisation=organisation,
            contact=contact,
            date=day,
            due_date=day + dt.timedelta(days=int(row.get("terms_days", 30))),
            reference=row.get("reference", ""),
        )
        invoice.save()
        for position, line in enumerate(row["lines"]):
            InvoiceLine(
                organisation=organisation,
                document=invoice,
                position=position,
                description=line["description"],
                quantity=Decimal(line["quantity"]),
                unit_price=Decimal(line["unit_price"]),
                account=_account(line.get("account", "4000"), subtype="revenue"),
                tax_code=code_for(line.get("tax_code", SALES_TAX), "sales", day, organisation),
            ).save()
        recalculate(invoice)
    return approve(invoice, None)


def _bill(organisation: Organisation, row: dict[str, Any], contact: Any, today: dt.date) -> Any:
    from numo9.purchases.bill_posting import approve
    from numo9.purchases.bills import recalculate
    from numo9.purchases.models import Bill, BillLine
    from numo9.tax.resolver import code_for

    day = today - dt.timedelta(days=int(row["days_ago"]))
    with org_context(organisation):
        bill = Bill(
            organisation=organisation,
            contact=contact,
            date=day,
            due_date=day + dt.timedelta(days=int(row.get("terms_days", 30))),
            supplier_invoice_no=row.get("supplier_invoice_no", ""),
            reference=row.get("reference", ""),
            created_by=None,
        )
        bill.save()
        for position, line in enumerate(row["lines"]):
            BillLine(
                organisation=organisation,
                document=bill,
                position=position,
                description=line["description"],
                quantity=Decimal(line["quantity"]),
                unit_price=Decimal(line["unit_price"]),
                account=_account(
                    line.get("account"), type="expense", itc_restriction_pct__isnull=True
                ),
                tax_code=code_for(
                    line.get("tax_code", PURCHASE_TAX), "purchase", day, organisation
                ),
            ).save()
        bill = recalculate(bill)
    from numo9.rbac.approvals import system_approval

    with system_approval():
        return approve(bill, None)


def add_documents(
    organisation: Organisation, *, version: int = SEED_VERSION, today: dt.date | None = None
) -> dict[str, int]:
    """Build the seed's invoices and bills in ``organisation``; how many of each were posted.

    A document the books refuse (its date falls in a filed GST/HST period or behind a lock date
    of a training organisation, say) is left out and logged — the rest still post.
    """
    section = load_seed(version).get("documents") or {}
    seed = load_seed(version)
    day = today or timezone.localdate()
    made = {"invoices": 0, "bills": 0}
    with org_context(organisation):
        contacts = _contacts(organisation, seed)
    for kind, build in (("invoices", _invoice), ("bills", _bill)):
        for row in section.get(kind, []):
            contact = contacts.get(row["contact"])
            if contact is None:
                continue
            try:
                with transaction.atomic():
                    build(organisation, row, contact, day)
            except Exception:  # noqa: BLE001 — one refused document never stops a demo
                logger.warning(
                    "demo %s for %s left out in organisation %s",
                    kind,
                    row["contact"],
                    organisation.pk,
                    exc_info=True,
                )
                continue
            made[kind] += 1
    return made
