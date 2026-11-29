"""The sales overview's figures (D-09-T02): tiles, money coming in by age, the customers owing the
most and the quotes by status.

- **Tiles** — Draft, Awaiting approval, Awaiting payment, Overdue: count and amount, taken from
  ``SalesListQuery.tab_counts`` — the list tabs' own numbers (one query source: a tile always
  opens a list of exactly its count, gap-06);
- **Aging** ("Money coming in") — the invoices still owed (the Awaiting payment tab's rows),
  **aged by the K-03 engine** (``reports.aging.age``, as K-03-T01 ``OpenDocument`` items, as at
  today in the organisation's time zone, by due date, default buckets Current / 1–30 / 31–60 /
  61–90 / Over 90): the bar adds up to the Awaiting payment tile and buckets like the aged
  receivables report. Credits (credit notes, prepayments) are left out of the bar — it shows what
  is coming in; the report nets them;
- **Top owing** — the five customers owed the most on those invoices, with the overdue part
  (everything past the Current bucket) and how many invoices;
- **Quotes** — count and total per quote status (the ``QuoteStatus`` enum, in its order), quotes
  not deleted.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db.models import Count, Sum

from .lists import TAB_LABELS, TILES, SalesListQuery
from .models import Quote, QuoteStatus

TOP_CUSTOMERS = 5
ZERO = Decimal("0.00")


def tiles(query: SalesListQuery) -> list[dict[str, Any]]:
    """The status tiles: the list tabs of the same keys (count and amount)."""
    counts = query.tab_counts()
    return [
        {
            "key": key,
            "label": str(TAB_LABELS[key]),
            "count": counts[key]["count"],
            "amount": counts[key]["amount"],
        }
        for key in TILES
    ]


def invoice_aging(query: SalesListQuery) -> Any:
    """The open invoices aged by the K-03 engine (``reports.aging.age``, default buckets, by due
    date, as at today). The open items are the Awaiting payment tab's rows — current revisions,
    what is still owed after payments and credit notes — read in one query of values (10,000
    invoices, D-09-T11) and handed to the engine as K-03 ``OpenDocument`` items, so the bar adds
    up to the Awaiting payment tile and buckets exactly as the aged receivables report."""
    from numo9.reports.aging import age, buckets_from
    from numo9.reports.open_items import OpenDocument

    rows = (
        query.rows("awaiting_payment")
        .filter(due__gt=0)
        .order_by()
        .values(
            "pk",
            "public_id",
            "contact_id",
            "number",
            "date",
            "due_date",
            "current_total",
            "due",
            "currency",
        )
    )
    items = [
        OpenDocument(
            side="receivables",
            kind="invoice",
            contact_id=row["contact_id"],
            document=row["number"],
            ref=str(row["public_id"]),
            date=row["date"],
            due_date=row["due_date"],
            original=Decimal(row["current_total"]),
            outstanding=Decimal(row["due"]),
            currency=row["currency"],
        )
        for row in rows
    ]
    return age(items, query.today, "due_date", buckets_from())


def aging(query: SalesListQuery, aged: Any = None) -> list[dict[str, Any]]:
    """Money coming in by age: amount and count of every bucket."""
    aged = aged if aged is not None else invoice_aging(query)
    totals, counts = aged.totals(), aged.counts()
    return [
        {
            "key": bucket.key,
            "label": bucket.label,
            "count": counts[bucket.key],
            "amount": totals[bucket.key].quantize(ZERO),
        }
        for bucket in aged.buckets
    ]


def top_owing(query: SalesListQuery, aged: Any = None) -> list[dict[str, Any]]:
    """The customers owed the most (open invoices), with the overdue part."""
    from numo9.contacts.models import Contact

    aged = aged if aged is not None else invoice_aging(query)
    current = aged.buckets[0].key
    ranked = sorted(aged.rows.values(), key=lambda row: -row.total)
    contacts = {
        c.pk: c
        for c in Contact._base_manager.filter(
            organisation=query.organisation, pk__in=[r.contact_id for r in ranked]
        )
    }
    ranked.sort(key=lambda row: (-row.total, contacts[row.contact_id].display_name))
    return [
        {
            "id": str(contacts[row.contact_id].public_id),
            "name": contacts[row.contact_id].display_name,
            "owed": row.total.quantize(ZERO),
            "overdue": (row.total - row.amounts[current]).quantize(ZERO),
            "invoices": sum(row.counts.values()),
        }
        for row in ranked[:TOP_CUSTOMERS]
        if row.total > ZERO
    ]


def quotes_by_status(query: SalesListQuery) -> list[dict[str, Any]]:
    """Count and total of the quotes per status, every status of the enum (zero included)."""
    found: dict[str, dict[str, Any]] = {
        str(row["status"]): dict(row)
        for row in Quote._base_manager.filter(
            organisation=query.organisation, deleted_at__isnull=True
        )
        .values("status")
        .annotate(n=Count("pk"), amount=Sum("total"))
    }
    return [
        {
            "key": str(status),
            "label": str(status.label),
            "count": int(found.get(str(status), {}).get("n") or 0),
            "amount": Decimal(found.get(str(status), {}).get("amount") or 0).quantize(ZERO),
        }
        for status in QuoteStatus
    ]
