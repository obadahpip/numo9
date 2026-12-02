"""The fact builder of the inventory analytics (H-09-T04, T05; definitions:
``docs/analytics/metrics.md``).

``SalesItemFact`` rows are built from the **posted sales documents and the stock movements**:

- an invoice posted (approved, sent, partially paid, paid) or void — one ``invoice`` row per line
  of its **current revision** that has an item, dated the invoice date: base quantity, net revenue
  converted at the document rate (``to_base(net, rate)``: the revenue line of its journal) and
  COGS = − Σ total cost of the revision's issue movements of that line (the originals: a void
  reverses them on the void date, which the ``void`` rows mirror); a void invoice has the same
  figures negated as ``void`` rows on its void journal's date;
- a credit note posted (approved, partially applied, applied, void) — one ``credit_note`` row per
  line with an item, negative, on its own date; COGS = − the total cost of its return movement
  (stock back at the invoice's cost), none when the goods don't come back;
- a cost correction (H-05 revaluation, source ``inventory.cost_correction``) of a movement of a
  **current** invoice revision or of a posted credit note — a ``cost_adjustment`` row (COGS only)
  on the correction's date, attributed to the corrected movement's line.

Superseded revisions never count: their journal and movements were reversed on their own date
(D-03b, H-04-T09), so the facts tie to the general ledger (``tieout``) while counting each sale
once. Location: the stock movement's (tracked items); customer: the document's contact; category,
type and the customer's price list as they are when the row is built.

Builds:

- ``refresh_invoice(invoice)`` / ``refresh_credit_note(note)`` — the incremental update: the
  document's rows (and the cost corrections of its movements) are replaced in the caller's
  transaction. Called by the sales services once the document is saved: invoice approval,
  revision and void, credit-note approval (``numo9.inventory.sales_hooks.sales_facts``).
- ``rebuild(organisation)`` — the full rebuild (nightly job and Refresh): every row of the
  organisation replaced in one transaction under an advisory lock, so it is **idempotent** and two
  runs never interleave; the freshness stamp (``SalesFactState``) is written with it.
- ``tieout(organisation, date_from, date_to)`` — the facts against the general ledger for a period.
"""

from __future__ import annotations

import datetime as dt
import time
import uuid
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import connection, transaction
from django.db.models import Min, Q, Sum

from numo9.currencies.conversion import to_base
from numo9.tenancy.context import org_context

from . import sources
from .analytics_models import FactDocument, FactKind, SalesFactState, SalesItemFact
from .models import MovementType, StockMovement

ZERO = Decimal("0.00")
#: Invoice statuses that posted (``sales.models.POSTED_STATUSES``) — a void one counts with its
#: ``void`` rows.
INVOICE_STATUSES = ("approved", "sent", "partially_paid", "paid", "void")
CREDIT_STATUSES = ("approved", "partially_applied", "applied", "void")
BATCH = 5000
#: Advisory lock namespace of a full rebuild (the organisation id is the second key).
LOCK_NAMESPACE = 9091


# ---- context shared by every row: item, customer -------------------------------------------------


@dataclass
class _Context:
    organisation: Any
    items: dict[int, tuple[str, int | None]]  # item id → (type, category id)
    price_lists: dict[int, int]  # contact id → price list id

    @classmethod
    def load(cls, organisation: Any, item_ids: Iterable[int], contact_ids: Iterable[int]) -> Any:
        from numo9.items.models import ContactPriceList, Item

        items: dict[int, tuple[str, int | None]] = {
            pk: (kind, category)
            for pk, kind, category in Item._base_manager.filter(
                organisation_id=organisation.pk, pk__in=set(item_ids)
            ).values_list("pk", "type", "category_id")
        }
        lists = dict(
            ContactPriceList._base_manager.filter(
                organisation_id=organisation.pk,
                contact_id__in=set(contact_ids),
                deleted_at__isnull=True,
            ).values_list("contact_id", "price_list_id")
        )
        return cls(organisation, items, lists)

    def fact(self, *, item_id: int, contact_id: int, **values: Any) -> SalesItemFact:
        kind, category = self.items[item_id]
        return SalesItemFact(
            organisation_id=self.organisation.pk,
            item_id=item_id,
            customer_id=contact_id,
            category_id=category,
            price_list_id=self.price_lists.get(contact_id),
            item_type=kind,
            **values,
        )


def _negated(row: SalesItemFact, kind: str, date: dt.date) -> SalesItemFact:
    return SalesItemFact(
        organisation_id=row.organisation_id,
        date=date,
        kind=kind,
        item_id=row.item_id,
        location_id=row.location_id,
        customer_id=row.customer_id,
        category_id=row.category_id,
        price_list_id=row.price_list_id,
        item_type=row.item_type,
        qty_base=-row.qty_base,
        revenue_base=-row.revenue_base,
        cogs_base=-row.cogs_base,
        document_type=row.document_type,
        document_id=row.document_id,
        revision_id=row.revision_id,
        line_id=row.line_id,
        document_number=row.document_number,
    )


def _qty(base_qty: Any, quantity: Any) -> Decimal:
    return Decimal(base_qty if base_qty is not None else quantity)


def _issued(
    source_type: str, source_ids: list[str], organisation: Any
) -> dict[tuple[str, str], Any]:
    """(source id, source line) → {cost, location} of the original (not reversal) issue movements
    of the given documents (a revision's issues, a credit note's returns)."""
    if not source_ids:
        return {}
    rows = (
        StockMovement._base_manager.filter(
            organisation_id=organisation.pk,
            source_type=source_type,
            source_id__in=source_ids,
            type=MovementType.ISSUE,
            reversal_of__isnull=True,
        )
        .values("source_id", "source_line_id")
        .annotate(cost=Sum("total_cost"), location=Min("location_id"))
        .order_by()
    )
    return {(r["source_id"], r["source_line_id"]): r for r in rows}


# ---- invoices ----------------------------------------------------------------------------------


def _invoice_rows(organisation: Any, invoices: Q | None = None) -> list[SalesItemFact]:
    from numo9.sales.models import Invoice, InvoiceLine

    heads = {
        row["pk"]: row
        for row in Invoice._base_manager.filter(
            Q(organisation_id=organisation.pk)
            & Q(status__in=INVOICE_STATUSES, is_opening=False, current_revision__isnull=False)
            & (invoices or Q())
        ).values(
            "pk",
            "public_id",
            "number",
            "date",
            "contact_id",
            "exchange_rate",
            "status",
            "void_entry__date",
            "current_revision__public_id",
            "current_revision__number_display",
        )
    }
    if not heads:
        return []
    lines = list(
        InvoiceLine._base_manager.filter(
            organisation_id=organisation.pk, document_id__in=list(heads), item_id__isnull=False
        )
        .values("document_id", "public_id", "item_id", "base_qty", "quantity", "net")
        .order_by("document_id", "position", "pk")
    )
    revisions = sorted({str(h["current_revision__public_id"]) for h in heads.values()})
    issued = _issued(sources.INVOICE_REVISION, revisions, organisation)
    ctx = _Context.load(
        organisation, (r["item_id"] for r in lines), (h["contact_id"] for h in heads.values())
    )
    out: list[SalesItemFact] = []
    for line in lines:
        head = heads[line["document_id"]]
        revision = str(head["current_revision__public_id"])
        moved = issued.get((revision, str(line["public_id"])))
        row = ctx.fact(
            item_id=line["item_id"],
            contact_id=head["contact_id"],
            date=head["date"],
            kind=FactKind.INVOICE,
            location_id=moved["location"] if moved else None,
            qty_base=_qty(line["base_qty"], line["quantity"]),
            revenue_base=to_base(Decimal(line["net"]), Decimal(head["exchange_rate"])),
            cogs_base=-Decimal(moved["cost"] or 0) if moved else ZERO,
            document_type=FactDocument.INVOICE,
            document_id=head["public_id"],
            revision_id=head["current_revision__public_id"],
            line_id=line["public_id"],
            document_number=head["current_revision__number_display"] or head["number"],
        )
        out.append(row)
        if head["status"] == "void":
            out.append(_negated(row, FactKind.VOID, head["void_entry__date"] or head["date"]))
    return out


# ---- credit notes ------------------------------------------------------------------------------


def _credit_rows(organisation: Any, notes: Q | None = None) -> list[SalesItemFact]:
    from numo9.sales.models import CreditNote, CreditNoteLine

    heads = {
        row["pk"]: row
        for row in CreditNote._base_manager.filter(
            Q(organisation_id=organisation.pk) & Q(status__in=CREDIT_STATUSES) & (notes or Q())
        ).values(
            "pk",
            "public_id",
            "number",
            "date",
            "contact_id",
            "exchange_rate",
            "status",
            "void_entry__date",
        )
    }
    if not heads:
        return []
    lines = list(
        CreditNoteLine._base_manager.filter(
            organisation_id=organisation.pk, document_id__in=list(heads), item_id__isnull=False
        )
        .values("document_id", "public_id", "item_id", "base_qty", "quantity", "net")
        .order_by("document_id", "position", "pk")
    )
    returned = _issued(
        sources.CREDIT_NOTE, sorted({str(h["public_id"]) for h in heads.values()}), organisation
    )
    ctx = _Context.load(
        organisation, (r["item_id"] for r in lines), (h["contact_id"] for h in heads.values())
    )
    out: list[SalesItemFact] = []
    for line in lines:
        head = heads[line["document_id"]]
        moved = returned.get((str(head["public_id"]), str(line["public_id"])))
        row = ctx.fact(
            item_id=line["item_id"],
            contact_id=head["contact_id"],
            date=head["date"],
            kind=FactKind.CREDIT_NOTE,
            location_id=moved["location"] if moved else None,
            qty_base=-_qty(line["base_qty"], line["quantity"]),
            revenue_base=-to_base(Decimal(line["net"]), Decimal(head["exchange_rate"])),
            cogs_base=-Decimal(moved["cost"] or 0) if moved else ZERO,
            document_type=FactDocument.CREDIT_NOTE,
            document_id=head["public_id"],
            revision_id=None,
            line_id=line["public_id"],
            document_number=head["number"],
        )
        out.append(row)
        if head["status"] == "void" and head["void_entry__date"] is not None:
            out.append(_negated(row, FactKind.VOID, head["void_entry__date"]))
    return out


# ---- cost corrections --------------------------------------------------------------------------


def _correction_rows(organisation: Any, documents: dict[str, SalesItemFact]) -> list[SalesItemFact]:
    """Cost corrections of the movements of the facts' documents (``documents``: source id —
    current revision or credit note — → one of its rows, for the references)."""
    if not documents:
        return []
    rows = list(
        StockMovement._base_manager.filter(
            organisation_id=organisation.pk,
            type=MovementType.REVALUATION,
            adjusts__source_type__in=(sources.INVOICE_REVISION, sources.CREDIT_NOTE),
            adjusts__source_id__in=list(documents),
        )
        .exclude(total_cost=0)
        .values(
            "date",
            "item_id",
            "location_id",
            "total_cost",
            "adjusts__source_id",
            "adjusts__source_line_id",
        )
        .order_by("date", "pk")
    )
    out: list[SalesItemFact] = []
    for row in rows:
        like = documents[row["adjusts__source_id"]]
        out.append(
            SalesItemFact(
                organisation_id=organisation.pk,
                date=row["date"],
                kind=FactKind.COST_ADJUSTMENT,
                item_id=row["item_id"],
                location_id=row["location_id"],
                customer_id=like.customer_id,
                category_id=like.category_id,
                price_list_id=like.price_list_id,
                item_type=like.item_type,
                qty_base=Decimal(0),
                revenue_base=ZERO,
                cogs_base=-Decimal(row["total_cost"]),
                document_type=like.document_type,
                document_id=like.document_id,
                revision_id=like.revision_id,
                line_id=_uuid(row["adjusts__source_line_id"]) or like.line_id,
                document_number=like.document_number,
            )
        )
    return out


def _uuid(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(value) if value else None
    except ValueError:
        return None


def _with_corrections(organisation: Any, rows: list[SalesItemFact]) -> list[SalesItemFact]:
    documents: dict[str, SalesItemFact] = {}
    for row in rows:
        key = row.revision_id if row.document_type == FactDocument.INVOICE else row.document_id
        documents.setdefault(str(key), row)
    return rows + _correction_rows(organisation, documents)


def build_rows(organisation: Any) -> list[SalesItemFact]:
    """Every fact row of the organisation, unsaved."""
    with org_context(organisation):
        rows = _invoice_rows(organisation) + _credit_rows(organisation)
        return _with_corrections(organisation, rows)


# ---- writes ------------------------------------------------------------------------------------


def _chunks(rows: list[SalesItemFact]) -> Iterator[list[SalesItemFact]]:
    for start in range(0, len(rows), BATCH):
        yield rows[start : start + BATCH]


def _insert(rows: list[SalesItemFact]) -> None:
    for chunk in _chunks(rows):
        SalesItemFact._base_manager.bulk_create(chunk)


def _replace_document(organisation: Any, document_type: str, document_id: Any) -> None:
    SalesItemFact._base_manager.filter(
        organisation_id=organisation.pk, document_type=document_type, document_id=document_id
    ).delete()


def refresh_invoice(invoice: Any) -> int:
    """Replace one invoice's rows (incremental update on approval, revision, void)."""
    organisation = invoice.organisation
    with org_context(organisation), transaction.atomic():
        _replace_document(organisation, FactDocument.INVOICE, invoice.public_id)
        rows = _with_corrections(organisation, _invoice_rows(organisation, Q(pk=invoice.pk)))
        _insert(rows)
        _touch(organisation)
        return len(rows)


def refresh_credit_note(note: Any) -> int:
    """Replace one credit note's rows (incremental update on approval)."""
    organisation = note.organisation
    with org_context(organisation), transaction.atomic():
        _replace_document(organisation, FactDocument.CREDIT_NOTE, note.public_id)
        rows = _with_corrections(organisation, _credit_rows(organisation, Q(pk=note.pk)))
        _insert(rows)
        _touch(organisation)
        return len(rows)


def _touch(organisation: Any) -> None:
    """An incremental update moves ``updated_at`` of the freshness row (when there is one)."""
    from django.utils import timezone

    SalesFactState._base_manager.filter(organisation_id=organisation.pk).update(
        updated_at=timezone.now()
    )


@dataclass(frozen=True)
class RebuildResult:
    rows: int
    duration_ms: int
    built_at: Any


def rebuild(organisation: Any) -> RebuildResult:
    """Full, idempotent rebuild of the organisation's facts (module docstring)."""
    from django.utils import timezone

    started = time.monotonic()
    with org_context(organisation), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_xact_lock(%s, %s)", [LOCK_NAMESPACE, organisation.pk]
            )
        SalesItemFact._base_manager.filter(organisation_id=organisation.pk).delete()
        rows = build_rows(organisation)
        _insert(rows)
        now = timezone.now()
        duration = int((time.monotonic() - started) * 1000)
        SalesFactState._base_manager.update_or_create(
            organisation=organisation,
            defaults={"built_at": now, "rows": len(rows), "duration_ms": duration},
        )
    return RebuildResult(len(rows), duration, now)


# ---- tie-out (H-09-T04 acceptance) -------------------------------------------------------------


@dataclass(frozen=True)
class Tieout:
    """Facts against the general ledger for a period (accounting book)."""

    fact_revenue: Decimal
    fact_cogs: Decimal
    gl_revenue: Decimal
    gl_cogs: Decimal
    #: Revenue of sales lines without an item (posted, not ranked).
    unattributed_revenue: Decimal

    @property
    def revenue_difference(self) -> Decimal:
        return self.gl_revenue - self.fact_revenue - self.unattributed_revenue

    @property
    def cogs_difference(self) -> Decimal:
        return self.gl_cogs - self.fact_cogs


def _itemless_revenue(organisation: Any, date_from: dt.date, date_to: dt.date) -> Decimal:
    """Net revenue of current-revision invoice lines and credit-note lines without an item."""
    total = ZERO
    for row in _plain_rows(organisation):
        if date_from <= row[0] <= date_to:
            total += row[1]
    return total


def _plain_rows(organisation: Any) -> list[tuple[dt.date, Decimal]]:
    from numo9.sales.models import CreditNoteLine, InvoiceLine

    out: list[tuple[dt.date, Decimal]] = []
    invoice_lines = InvoiceLine._base_manager.filter(
        organisation_id=organisation.pk,
        item_id__isnull=True,
        document__status__in=INVOICE_STATUSES,
        document__is_opening=False,
        document__current_revision__isnull=False,
    ).values_list(
        "net",
        "document__exchange_rate",
        "document__date",
        "document__status",
        "document__void_entry__date",
    )
    for net, rate, date, status, void_date in invoice_lines:
        amount = to_base(Decimal(net), Decimal(rate))
        out.append((date, amount))
        if status == "void":
            out.append((void_date or date, -amount))
    note_lines = CreditNoteLine._base_manager.filter(
        organisation_id=organisation.pk,
        item_id__isnull=True,
        document__status__in=CREDIT_STATUSES,
    ).values_list(
        "net",
        "document__exchange_rate",
        "document__date",
        "document__status",
        "document__void_entry__date",
    )
    for net, rate, date, status, void_date in note_lines:
        amount = -to_base(Decimal(net), Decimal(rate))
        out.append((date, amount))
        if status == "void" and void_date is not None:
            out.append((void_date, -amount))
    return out


def tieout(organisation: Any, date_from: dt.date, date_to: dt.date) -> Tieout:
    """Σ facts of the period against the accounting book: revenue = credits − debits of revenue
    accounts in the sales documents' journals (invoices, revisions, reversals, voids, credit
    notes); COGS = debits − credits of cost-of-sales accounts in the stock journals of sales
    movements and their cost corrections."""
    from numo9.ledger.balances import posted_lines
    from numo9.ledger.models import AccountSubtype, AccountType, Book

    with org_context(organisation):
        facts = SalesItemFact._base_manager.filter(
            organisation_id=organisation.pk, date__gte=date_from, date__lte=date_to
        ).aggregate(revenue=Sum("revenue_base"), cogs=Sum("cogs_base"))
        lines = posted_lines(
            Book.ACCOUNTING, date_from=date_from, date_to=date_to, organisation=organisation
        )
        revenue = lines.filter(
            account__type=AccountType.REVENUE,
            entry__source_type__in=("sales.invoice", FactDocument.CREDIT_NOTE),
        ).aggregate(c=Sum("credit"), d=Sum("debit"))
        cogs = lines.filter(
            account__subtype=AccountSubtype.COST_OF_SALES,
            entry__source_type__in=(
                sources.INVOICE_REVISION,
                sources.CREDIT_NOTE,
                sources.COST_CORRECTION,
            ),
        ).aggregate(c=Sum("credit"), d=Sum("debit"))

        def money(value: Any) -> Decimal:
            return Decimal(value or 0).quantize(Decimal("0.01"))

        return Tieout(
            fact_revenue=money(facts["revenue"]),
            fact_cogs=money(facts["cogs"]),
            gl_revenue=money(revenue["c"]) - money(revenue["d"]),
            gl_cogs=money(cogs["d"]) - money(cogs["c"]),
            unattributed_revenue=_itemless_revenue(organisation, date_from, date_to),
        )


def summarize(rows: Iterable[SalesItemFact]) -> dict[int, dict[str, Decimal]]:
    """Σ quantity, revenue and COGS per item of unsaved or saved rows (tests, recomputation)."""
    out: dict[int, dict[str, Decimal]] = defaultdict(
        lambda: {"qty": Decimal(0), "revenue": ZERO, "cogs": ZERO}
    )
    for row in rows:
        figures = out[row.item_id]
        figures["qty"] += Decimal(row.qty_base)
        figures["revenue"] += Decimal(row.revenue_base)
        figures["cogs"] += Decimal(row.cogs_base)
    return dict(out)
