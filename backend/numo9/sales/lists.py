"""``SalesListQuery`` — the one query behind the invoices list tabs and the sales overview tiles
(D-09-T01).

The D-09 business rule is "tile counts come from the same query as list tabs": the overview's
"Overdue 3" tile and the list's "Overdue (3)" tab are both ``tab_counts()`` of this module, and the
rows the Overdue tab lists are ``rows("overdue")`` — the same filter (``tab_filter``). Nothing
else counts invoices for the list or the overview.

**Current revisions.** Every figure is the invoice's **current revision** (D-03b, ADR-0006): the
number shown is the revision's ("101-1"), the total is the revision's; a superseded revision is
never a row and never counted. Amount due = current total − payments and customer credits
allocated (``amount_paid``) − credit notes applied (still applied), never below zero; only posted,
open invoices (approved, sent, partially paid) owe anything.

**Tabs** (``TABS``):

- ``all`` — every invoice not deleted, **voided ones only with "Show voided"** (``show_voided``);
- ``draft``, ``awaiting_approval``, ``paid``, ``void`` — that status;
- ``awaiting_payment`` — posted and still open: approved, sent or partially paid;
- ``overdue`` — open, due date **before today in the organisation's time zone** and an amount due
  above zero (the D-09 rule);
- ``credit_notes`` — the credit notes (not deleted), listed in their own rows;
- ``revised`` — invoices whose current revision is 1 or later (101-1…, the "Revised" badge),
  voided ones only with "Show voided" (Y-02-T12: the mobile list's Revised filter).

Each tab has a count and an amount: what is still owed for ``awaiting_payment`` and ``overdue``,
the documents' totals for the others. Tab counts are the whole organisation's — the search and
filters of the open tab never change them (as on the bills list, E-02-T15), so the tabs and the
overview tiles always agree.

**Filters** (``SalesListFilters``): text search (number, current revision number, reference,
customer, amount), customer, statuses within the tab, date and due-date ranges, amount range.
**Sorting** (``parse_sort``): ``number``, ``customer``, ``date``, ``due_date``, ``total``,
``amount_due``, ``status``, ``reference``, each ascending or descending (``-date``), several
comma-separated; ties always end on the newest first, so pages never repeat or skip a row.
Pagination is the server's (``page``): a 10,000-invoice organisation reads 50 rows a page
(D-09-T11 budget, ``tests/test_sales_list_performance.py``).
"""

from __future__ import annotations

import contextlib
import datetime as dt
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from django.db.models import (
    Case,
    Count,
    DecimalField,
    ExpressionWrapper,
    F,
    OuterRef,
    Q,
    QuerySet,
    Subquery,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce, Greatest
from django.utils.translation import gettext_lazy as _

from .models import CreditApplication, CreditNote, CreditNoteStatus, Invoice, InvoiceStatus

TABS: tuple[str, ...] = (
    "all",
    "draft",
    "awaiting_approval",
    "awaiting_payment",
    "overdue",
    "paid",
    "credit_notes",
    "void",
    "revised",
)
#: The overview's status tiles, in order (a subset of the tabs: the same numbers).
TILES: tuple[str, ...] = ("draft", "awaiting_approval", "awaiting_payment", "overdue")
TAB_LABELS = {
    "all": _("All"),
    "draft": _("Draft"),
    "awaiting_approval": _("Awaiting approval"),
    "awaiting_payment": _("Awaiting payment"),
    "overdue": _("Overdue"),
    "paid": _("Paid"),
    "credit_notes": _("Credit notes"),
    "void": _("Void"),
    "revised": _("Revised"),
}
#: Posted invoices that can still be owed money.
OPEN_STATUSES = (InvoiceStatus.APPROVED, InvoiceStatus.SENT, InvoiceStatus.PARTIALLY_PAID)
#: Tabs whose amount is what is still owed (the others: the documents' totals).
OWED_TABS = frozenset({"awaiting_payment", "overdue"})
#: Sort keys → the column ordered by (invoices; credit notes use what they have).
SORTS: dict[str, str] = {
    "number": "number",
    "customer": "contact__display_name",
    "date": "date",
    "due_date": "due_date",
    "total": "current_total",
    "amount_due": "due",
    "status": "status",
    "reference": "reference",
}
NOTE_SORTS: dict[str, str] = {
    "number": "number",
    "customer": "contact__display_name",
    "date": "date",
    "due_date": "date",
    "total": "total",
    "amount_due": "total",
    "status": "status",
    "reference": "reference",
}
DEFAULT_SORT: tuple[str, ...] = ("-date",)
PAGE_SIZE = 50
MAX_PAGE_SIZE = 200
ZERO = Decimal("0.00")
MONEY = DecimalField(max_digits=18, decimal_places=2)
CREDIT_NOTES_FEATURE = "accounting.credit_notes.read"


class ListQueryError(ValueError):
    """A tab, sort or filter the list doesn't have (the API answers 400 with ``code``)."""

    def __init__(self, message: Any, code: str) -> None:
        super().__init__(str(message))
        self.code = code


@dataclass(frozen=True)
class SalesListFilters:
    """What narrows the rows of the open tab (never the tab counts)."""

    q: str = ""
    customer: str | None = None  # the customer's public id
    statuses: tuple[str, ...] = ()
    date_from: dt.date | None = None
    date_to: dt.date | None = None
    due_from: dt.date | None = None
    due_to: dt.date | None = None
    amount_min: Decimal | None = None
    amount_max: Decimal | None = None


def parse_sort(text: str | None) -> tuple[str, ...]:
    """``"-amount_due,customer"`` → ``("-amount_due", "customer")``; empty → newest first."""
    keys = tuple(part.strip() for part in (text or "").split(",") if part.strip())
    if not keys:
        return DEFAULT_SORT
    for key in keys:
        if key.lstrip("-") not in SORTS:
            raise ListQueryError(
                _("The list can't be sorted by %(key)s.") % {"key": key[:40]},
                code="sales.list.bad_sort",
            )
    return keys


def _ordering(keys: tuple[str, ...], columns: dict[str, str]) -> list[Any]:
    out: list[Any] = []
    for key in keys:
        column = columns[key.lstrip("-")]
        out.append(F(column).desc(nulls_last=True) if key.startswith("-") else F(column).asc())
    return [*out, F("date").desc(), F("pk").desc()]  # a stable end: pages never overlap


def _credited() -> Coalesce:
    """Σ credit notes applied to the outer invoice (still applied)."""
    rows = (
        CreditApplication._base_manager.filter(invoice_id=OuterRef("pk"), reversed_at__isnull=True)
        .order_by()
        .values("invoice_id")
        .annotate(total=Sum("amount"))
        .values("total")
    )
    return Coalesce(Subquery(rows, output_field=MONEY), Value(ZERO, output_field=MONEY))


def _amount(text: str) -> Decimal | None:
    with contextlib.suppress(InvalidOperation, ValueError):
        return Decimal(text.replace(",", "").replace("$", "").strip())
    return None


class SalesListQuery:
    """The invoices list and the sales overview of one organisation (module docstring)."""

    def __init__(self, organisation: Any, today: dt.date | None = None) -> None:
        from numo9.contacts.models import organisation_today

        self.organisation = organisation
        self.today = today or organisation_today(organisation)

    # ---- the base sets --------------------------------------------------------------------------

    def invoices(self) -> QuerySet[Invoice]:
        """Every invoice not deleted, at its current revision: ``current_total``, ``credited``
        and ``due`` (what is still owed) annotated."""
        rows: QuerySet[Invoice] = (
            Invoice._base_manager.filter(organisation=self.organisation, deleted_at__isnull=True)
            # The invoice row carries its current revision's figures: saving a revision
            # writes them (``revise``), so no join is needed to count or sum.
            .annotate(current_total=F("total"))
            .annotate(credited=_credited())
            .annotate(
                due=Case(
                    When(
                        status__in=OPEN_STATUSES,
                        then=Greatest(
                            ExpressionWrapper(
                                F("current_total") - F("amount_paid") - F("credited"),
                                output_field=MONEY,
                            ),
                            Value(ZERO, output_field=MONEY),
                        ),
                    ),
                    default=Value(ZERO, output_field=MONEY),
                    output_field=MONEY,
                )
            )
        )
        return rows

    def credit_notes(self) -> QuerySet[CreditNote]:
        rows: QuerySet[CreditNote] = CreditNote._base_manager.filter(
            organisation=self.organisation, deleted_at__isnull=True
        )
        return rows

    # ---- tabs ---------------------------------------------------------------------------------

    def tab_filter(self, tab: str, *, show_voided: bool = False) -> Q:
        """The filter of one invoice tab (also the overview tile of the same key)."""
        if tab == "all":
            return Q() if show_voided else ~Q(status=InvoiceStatus.VOID)
        if tab == "awaiting_payment":
            return Q(status__in=OPEN_STATUSES)
        if tab == "overdue":
            return Q(status__in=OPEN_STATUSES, due_date__lt=self.today, due__gt=0)
        if tab in ("draft", "awaiting_approval", "paid", "void"):
            return Q(status=tab)
        if tab == "revised":
            revised = Q(current_revision__revision__gte=1)
            return revised if show_voided else revised & ~Q(status=InvoiceStatus.VOID)
        raise ListQueryError(
            _("There's no %(tab)s tab on the invoices list.") % {"tab": str(tab)[:40]},
            code="sales.list.bad_tab",
        )

    def credit_notes_included(self) -> bool:
        """The package includes credit notes (else their tab is shown locked, never counted)."""
        from numo9.catalogue.entitlements import get_resolver

        return bool(get_resolver().allows(self.organisation, CREDIT_NOTES_FEATURE))

    def tab_counts(self, *, show_voided: bool = False) -> dict[str, dict[str, Any]]:
        """Count and amount of every tab: one grouped query for the invoice tabs (by status and
        whether overdue — the ``tab_filter`` conditions, summed per tab here, so a 10,000-invoice
        organisation is read once), one for the credit notes (``None`` when the package has no
        credit notes)."""
        groups = self._groups()

        def summed(rows: list[dict[str, Any]], amount: str) -> dict[str, Any]:
            value = sum((Decimal(r[amount] or 0) for r in rows), ZERO)
            return {
                "count": sum(int(r["n"]) for r in rows),
                "amount": value.quantize(ZERO),
                "gated": False,
            }

        def where(*statuses: str) -> list[dict[str, Any]]:
            return [r for r in groups if r["status"] in statuses]

        shown = [r for r in groups if show_voided or r["status"] != InvoiceStatus.VOID]
        return {
            "all": summed(shown, "total"),
            "draft": summed(where(InvoiceStatus.DRAFT), "total"),
            "awaiting_approval": summed(where(InvoiceStatus.AWAITING_APPROVAL), "total"),
            "awaiting_payment": summed(where(*OPEN_STATUSES), "owed"),
            "overdue": summed([r for r in groups if r["late"]], "owed"),
            "paid": summed(where(InvoiceStatus.PAID), "total"),
            "credit_notes": self._note_counts(),
            "void": summed(where(InvoiceStatus.VOID), "total"),
            "revised": summed([r for r in shown if r["revised"]], "total"),
        }

    def _groups(self) -> list[dict[str, Any]]:
        """Invoices (not deleted) counted and summed by status, whether overdue and whether
        revised — the ``tab_filter`` conditions in one pass. The credit notes applied are joined
        once, aggregated per invoice (a hash join), not re-queried per row: on 10,000 invoices the
        correlated sub-select of ``invoices()`` would cost 10,000 lookups (D-09-T11)."""
        from django.db import connection

        sql = """
            WITH inv AS (
                SELECT i.status, i.due_date, i.total, COALESCE(r.revision, 0) > 0 AS revised,
                    CASE WHEN i.status = ANY(%(open)s)
                        THEN GREATEST(i.total - i.amount_paid - COALESCE(c.credited, 0), 0)
                        ELSE 0 END AS due
                FROM sales_invoice i
                LEFT JOIN (
                    SELECT invoice_id, SUM(amount) AS credited FROM sales_creditapplication
                    WHERE organisation_id = %(org)s AND reversed_at IS NULL GROUP BY invoice_id
                ) c ON c.invoice_id = i.id
                LEFT JOIN sales_invoicerevision r ON r.id = i.current_revision_id
                WHERE i.organisation_id = %(org)s AND i.deleted_at IS NULL
            )
            SELECT status,
                (status = ANY(%(open)s) AND due_date < %(today)s AND due > 0) AS late,
                revised, COUNT(*), COALESCE(SUM(total), 0), COALESCE(SUM(due), 0)
            FROM inv GROUP BY 1, 2, 3
        """
        params = {
            "org": self.organisation.pk,
            "open": [str(s) for s in OPEN_STATUSES],
            "today": self.today,
        }
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            return [
                {
                    "status": status,
                    "late": bool(late),
                    "revised": bool(revised),
                    "n": n,
                    "total": total,
                    "owed": owed,
                }
                for status, late, revised, n, total, owed in cursor.fetchall()
            ]

    def _note_counts(self) -> dict[str, Any]:
        if not self.credit_notes_included():
            return {"count": None, "amount": None, "gated": True}
        row = self.credit_notes().aggregate(
            n=Count("pk"),
            amount=Coalesce(
                Sum("total", filter=~Q(status=CreditNoteStatus.VOID)),
                Value(ZERO),
                output_field=MONEY,
            ),
        )
        return {
            "count": int(row["n"]),
            "amount": Decimal(row["amount"]).quantize(ZERO),
            "gated": False,
        }

    # ---- rows ---------------------------------------------------------------------------------

    def rows(
        self,
        tab: str = "all",
        filters: SalesListFilters | None = None,
        sort: tuple[str, ...] = DEFAULT_SORT,
        *,
        show_voided: bool = False,
    ) -> QuerySet[Any]:
        """The rows of ``tab`` narrowed by ``filters``, sorted (invoices, or credit notes)."""
        chosen = filters or SalesListFilters()
        if tab == "credit_notes":
            return self._note_rows(chosen, sort)
        rows = self.invoices().filter(self.tab_filter(tab, show_voided=show_voided))
        rows = self._narrow(rows, chosen, invoice=True)
        return rows.select_related("contact", "organisation", "current_revision").order_by(
            *_ordering(sort, SORTS)
        )

    def _note_rows(self, chosen: SalesListFilters, sort: tuple[str, ...]) -> QuerySet[CreditNote]:
        rows = self._narrow(self.credit_notes(), chosen, invoice=False)
        return rows.select_related("contact", "organisation", "invoice").order_by(
            *_ordering(sort, NOTE_SORTS)
        )

    def _narrow[M: Any](
        self, rows: QuerySet[M], chosen: SalesListFilters, *, invoice: bool
    ) -> QuerySet[M]:
        total = "current_total" if invoice else "total"
        if chosen.statuses:
            rows = rows.filter(status__in=chosen.statuses)
        if chosen.customer:
            rows = rows.filter(contact__public_id=chosen.customer)
        if chosen.date_from:
            rows = rows.filter(date__gte=chosen.date_from)
        if chosen.date_to:
            rows = rows.filter(date__lte=chosen.date_to)
        if invoice and chosen.due_from:
            rows = rows.filter(due_date__gte=chosen.due_from)
        if invoice and chosen.due_to:
            rows = rows.filter(due_date__lte=chosen.due_to)
        if chosen.amount_min is not None:
            rows = rows.filter(**{f"{total}__gte": chosen.amount_min})
        if chosen.amount_max is not None:
            rows = rows.filter(**{f"{total}__lte": chosen.amount_max})
        text = chosen.q.strip()
        if text:
            match = (
                Q(number__icontains=text)
                | Q(reference__icontains=text)
                | Q(contact__display_name__icontains=text)
            )
            if invoice:
                match |= Q(current_revision__number_display__icontains=text)
            amount = _amount(text)
            if amount is not None:
                match |= Q(**{total: amount})
            rows = rows.filter(match)
        return rows

    def page(
        self,
        tab: str = "all",
        filters: SalesListFilters | None = None,
        sort: tuple[str, ...] = DEFAULT_SORT,
        *,
        page: int = 1,
        page_size: int = PAGE_SIZE,
        show_voided: bool = False,
    ) -> tuple[int, list[Any]]:
        """``(count, rows of the page)`` — server pagination."""
        if tab == "credit_notes" and not self.credit_notes_included():
            from numo9.catalogue.drf import not_in_package

            raise not_in_package(CREDIT_NOTES_FEATURE)
        size = max(1, min(page_size, MAX_PAGE_SIZE))
        rows = self.rows(tab, filters, sort, show_voided=show_voided)
        count = rows.count()
        start = (max(1, page) - 1) * size
        return count, list(rows[start : start + size])
