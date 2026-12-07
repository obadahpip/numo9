"""Loaders — sales invoices / credit notes (T-01-T36) and bills / supplier credits (T-01-T38)
dated from the conversion date, posted through the real document services.

A Xero document is several rows (one per line); they are grouped by the document's ID
(``InvoiceID``), else by its number (and, for purchases, the supplier — supplier numbers are per
supplier). Each document is built as the editor builds one — header (contact, dates, reference,
currency, amounts are exclusive / inclusive / no tax), lines (description, quantity, unit price,
line discount %, account from the imported chart, tax code **valid on the document's date**,
T-01-T19) — its figures calculated by the D-01 calculator (tax per line, rounded per line: Xero's
line method), then **approved through its own service** so it posts exactly as one entered in
Numo9: D-03a ``sales.posting.approve`` (Xero's invoice number kept as the base number — the
number allocator keeps a number already set), D-06 ``sales.credit_notes.approve``, E-02
``purchases.bill_posting.approve``, E-03 ``purchases.supplier_credits.approve``. Lock dates,
filed periods and every journal rule apply; a refusal rejects that document with the reason.

- Documents dated **before** the conversion date are skipped (they are in the opening balances
  and the aged reports, T-01-T33 … T35); drafts and documents awaiting approval in Xero are
  imported as drafts (they post nothing); zero-total documents are skipped and counted.
- The calculated total is compared with Xero's: a difference (a rounding cent) is **reported per
  document** (``totals["variances"]``), never hidden.
- Re-import: a document already linked (``ExternalRef``) with the same total is skipped; one
  whose total changed in Xero is rejected with the reason (a posted document is revised in
  Numo9, never overwritten).
- Supplier invoice numbers: a bill whose supplier number is already on another bill of the same
  supplier is **imported, not blocked** (historic data): its number gets " (2)" and both bills
  are listed in ``totals["duplicates"]``.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.ledger.renumber import acting_as

from .. import refs
from ..dryrun import LoaderReport
from ..models import ExportType, ImportBatch
from . import common
from .common import ZERO, LoadError, SourceRow

DRAFT_STATUSES = ("draft", "submitted")


@dataclass(frozen=True)
class Kind:
    sales: bool
    credit: bool

    @property
    def external_type(self) -> str:
        return {
            (True, False): "sales_invoice",
            (True, True): "sales_credit_note",
            (False, False): "bill",
            (False, True): "supplier_credit",
        }[(self.sales, self.credit)]

    @property
    def side(self) -> str:
        return "sales" if self.sales else "purchase"

    def models(self) -> tuple[Any, Any]:
        if self.sales:
            from numo9.sales.models import CreditNote, CreditNoteLine, Invoice, InvoiceLine

            return (CreditNote, CreditNoteLine) if self.credit else (Invoice, InvoiceLine)
        from numo9.purchases.models import Bill, BillLine, SupplierCredit, SupplierCreditLine

        return (SupplierCredit, SupplierCreditLine) if self.credit else (Bill, BillLine)

    def recalculate(self, document: Any) -> Any:
        if self.sales and self.credit:
            from numo9.sales.credit_notes import recalculate as calc
        elif self.sales:
            from numo9.sales.posting import recalculate as calc  # type: ignore[assignment]
        elif self.credit:
            from numo9.purchases.supplier_credits import recalculate as calc  # type: ignore[assignment]
        else:
            from numo9.purchases.bills import recalculate as calc  # type: ignore[assignment]
        return calc(document)

    def approve(self, document: Any, user: Any) -> Any:
        if self.sales and self.credit:
            from numo9.sales.credit_notes import approve
        elif self.sales:
            from numo9.sales.posting import approve  # type: ignore[assignment]
        elif self.credit:
            from numo9.purchases.supplier_credits import approve  # type: ignore[assignment]
        else:
            from numo9.purchases.bill_posting import approve  # type: ignore[assignment]
        return approve(document, user)


def group_key(row: SourceRow, sales: bool) -> str:
    document_id = row.text("document_id").lower()
    if document_id:
        return document_id
    if sales:
        return row.text("number")
    return f"{common.name_key(row.text('contact_name'))}:{row.text('number')}"


def grouped(batch: ImportBatch, export_type: str, sales: bool) -> list[list[SourceRow]]:
    groups: dict[str, list[SourceRow]] = defaultdict(list)
    for row in common.rows(batch, export_type):
        groups[group_key(row, sales)].append(row)
    return list(groups.values())


def _supplier_number(contact: Any, number: str, exclude: Any = None) -> tuple[str, Any]:
    """(number to store, the bill already holding ``number`` or None)."""
    from numo9.purchases.uniqueness import number_conflict

    taken = number_conflict(contact, number, exclude=exclude)
    if taken is None:
        return number, None
    n = 2
    while number_conflict(contact, f"{number} ({n})", exclude=exclude) is not None:
        n += 1
    return f"{number} ({n})", taken


def build(
    batch: ImportBatch, kind: Kind, rows: list[SourceRow], cache: dict[str, Any]
) -> tuple[Any, dict[str, Any]]:
    """The draft document of ``rows`` (saved, figures calculated) and notes for the report."""
    header = rows[0]
    model, line_model = kind.models()
    contact = common.contact(batch, header.text("contact_id"), header.text("contact_name"))
    if contact is None:
        raise LoadError(
            _("%(contact)s isn't among the imported contacts.")
            % {"contact": header.text("contact_name")}
        )
    date = header.day("date") or batch.conversion_date  # the schema requires it
    due = header.day("due_date")
    tax_mode = header.text("amounts_are") or "exclusive"
    notes: dict[str, Any] = {}
    document = model(
        organisation=batch.organisation,
        contact=contact,
        date=date,
        due_date=due if due and due >= date else None,
        reference=header.text("reference")[:255],
        tax_mode=tax_mode,
        currency=(header.text("currency") or "CAD").upper(),
    )
    person = cache.get("_person")
    document.created_by = person
    number = header.text("number")
    if kind.sales:
        document.number = number  # Xero's number kept (D-03a keeps a number already set)
    elif kind.credit:
        document.supplier_reference = number
    else:
        stored, taken = _supplier_number(contact, number)
        document.supplier_invoice_no = stored
        if taken is not None:
            document.reference = (document.reference or number)[:255]
            notes["duplicate"] = {
                "number": number,
                "stored_as": stored,
                "contact": contact.display_name,
                "other": taken.number or str(taken.public_id),
            }
    document.save()
    for position, row in enumerate(rows):
        account = common.account(batch, row.text("account_code"), cache.setdefault("_acc", {}))
        if row.text("account_code") and account is None:
            raise LoadError(
                _("Account %(code)s isn't in the imported chart of accounts.")
                % {"code": row.text("account_code")}
            )
        tax = None
        if tax_mode != "no_tax":
            tax = common.tax_code(
                batch, row.text("tax_type"), date, kind.side, cache.setdefault("_tax", {})
            )
        discount = row.amount("discount")
        line = line_model(
            organisation=batch.organisation,
            document=document,
            position=position,
            description=row.text("description"),
            quantity=Decimal(str(row.get("quantity") or "1")),
            unit_price=Decimal(str(row.get("unit_amount") or "0")),
            account=account,
            tax_code=tax,
        )
        if discount:
            line.discount_type, line.discount_value = "percent", discount
        line.save()
    return kind.recalculate(document), notes


def load(batch: ImportBatch, context: dict[str, Any], *, sales: bool, name: str) -> LoaderReport:
    export_type = ExportType.SALES_INVOICES if sales else ExportType.BILLS
    report = LoaderReport(name)
    person = common.person(batch, context)
    for file_name, row_no, reason in common.rejected_rows(batch, export_type):
        report.reject(file_name, row_no, reason)
    cache: dict[str, Any] = {"_person": person}
    variances: list[dict[str, Any]] = []
    duplicates: list[dict[str, Any]] = []
    counted = {"before_conversion": 0, "zero": 0, "drafts": 0}
    total = ZERO
    for rows in grouped(batch, export_type, sales):
        header = rows[0]
        kind = Kind(sales, header.text("document_type") == "credit_note")
        key = group_key(header, sales)

        def write(
            rows: list[SourceRow] = rows,
            header: SourceRow = header,
            kind: Kind = kind,
            key: str = key,
        ) -> str:
            nonlocal total
            date = header.day("date")
            if date is None or date < batch.conversion_date:
                counted["before_conversion"] += 1
                return "skip"
            model, _line = kind.models()
            existing = refs.target_of(model, kind.external_type, key)
            expected = header.amount("total")
            if existing is not None:
                for row in rows:
                    common.written(batch, row, existing)
                if expected and Decimal(existing.total) != expected and existing.status != "draft":
                    raise LoadError(
                        _(
                            "%(number)s changed in Xero after it was imported (total %(xero)s, "
                            "Numo9 %(numo9)s): revise it in Numo9."
                        )
                        % {
                            "number": header.text("number"),
                            "xero": format(expected, "f"),
                            "numo9": format(Decimal(existing.total), "f"),
                        }
                    )
                return "skip"
            with acting_as(person):
                document, notes = build(batch, kind, rows, cache)
                if Decimal(document.total) == ZERO:
                    counted["zero"] += 1
                    document.soft_delete()
                    return "skip"
                if header.text("status") in DRAFT_STATUSES:
                    counted["drafts"] += 1
                else:
                    document = kind.approve(document, person)
            if expected and Decimal(document.total) != expected:
                variances.append(
                    {
                        "number": header.text("number"),
                        "file": header.file,
                        "row": header.row,
                        "xero": format(expected, "f"),
                        "numo9": format(Decimal(document.total), "f"),
                        "difference": format(Decimal(document.total) - expected, "f"),
                    }
                )
            if notes.get("duplicate"):
                duplicates.append(notes["duplicate"])
            total += Decimal(document.total) * (-1 if kind.credit else 1)
            common.link(batch, document, kind.external_type, key)
            for row in rows:
                common.written(batch, row, document)
            return "create"

        common.each(batch, report, header, write)
    report.totals = {
        "total": format(total, "f"),
        **{k: str(v) for k, v in counted.items()},
        "variances": variances,  # type: ignore[dict-item]
        "duplicates": duplicates,  # type: ignore[dict-item]
    }
    return report
