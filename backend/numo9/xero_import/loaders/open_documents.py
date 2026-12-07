"""Loaders — the invoices and bills open at the conversion date, by document (T-01-T34, T35).

The **aged receivables detail** and **aged payables detail** as at the day before the conversion
date list each document still open, with what was owed. Each becomes a C-05 **opening
document** (``conversion.documents.add_opening_invoice`` / ``add_opening_bill``): an ordinary
invoice or bill marked opening, dated as in Xero, with its original total (from the sales
invoices / bills export when the document is in it, else what was owed) and the outstanding
amount — so aging, statements, reminders and payments work on it as on any Numo9 document. It
posts nothing: the receivable / payable is in the conversion's control line (T-01-T33), and C-05
checks that the documents add up to it (``conversion.control_mismatch``).

- the invoice keeps Xero's number; the bill keeps the supplier's invoice number;
- the contact is the one the Xero contact became (by name: the aged reports have no ContactID);
- linked by ``ExternalRef`` ``opening_invoice`` (the number) / ``opening_bill`` (contact name key
  + number): a re-import leaves an unchanged document alone and replaces one whose outstanding
  amount changed (while the conversion is a draft);
- a credit (a negative line: an open credit note, an overpayment) can't be an opening document —
  rejected with the reason (enter it as a correcting opening journal);
- an aged report dated otherwise than the day before the conversion date is refused: its
  documents would not tie to the opening control line.
"""

from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.conversion.documents import (
    add_opening_bill,
    add_opening_invoice,
    remove_opening_document,
)
from numo9.conversion.models import OpeningDocument
from numo9.ledger.renumber import acting_as
from numo9.purchases.models import Bill
from numo9.sales.models import Invoice

from .. import refs
from ..dryrun import LoaderReport
from ..models import ExportType, ImportBatch
from . import common
from .common import ZERO, LoadError, SourceRow
from .opening import session_for

_WORD = re.compile(
    r"^(invoice|bill|credit note|sales credit note|supplier credit note|overpayment|"
    r"prepayment)\s+",
    re.IGNORECASE,
)


def number_of(row: SourceRow) -> str:
    return _WORD.sub("", row.text("transaction")).strip()


def is_credit(row: SourceRow) -> bool:
    words = row.text("transaction").casefold()
    return row.amount("total") < 0 or any(
        w in words for w in ("credit note", "overpayment", "prepayment")
    )


def document_totals(batch: ImportBatch, export_type: str) -> dict[str, Decimal]:
    totals: dict[str, Decimal] = {}
    for row in common.rows(batch, export_type):
        if row.get("total") not in (None, ""):
            totals[row.text("number").casefold()] = row.amount("total")
    return totals


def _run(batch: ImportBatch, context: dict[str, Any], *, receivables: bool) -> LoaderReport:
    export_type = ExportType.AGED_RECEIVABLES if receivables else ExportType.AGED_PAYABLES
    name = NAMES[receivables]
    report = LoaderReport(name)
    person = common.person(batch, context)
    for file_name, row_no, reason in common.rejected_rows(batch, export_type):
        report.reject(file_name, row_no, reason)
    day = batch.conversion_date - dt.timedelta(days=1)
    wrong = [f for f in common.files(batch, export_type) if f.as_at and f.as_at != day]
    for file in wrong:
        report.reject(
            file.name,
            None,
            _(
                "This report is as at %(as_at)s: the open documents must be as at %(day)s, the "
                "day before the conversion date."
            )
            % {"as_at": file.as_at.isoformat() if file.as_at else "", "day": day.isoformat()},
        )
    rows = [r for r in common.rows(batch, export_type) if r.file_id not in {f.pk for f in wrong}]
    if not rows:
        return report
    try:
        with acting_as(person), common.attributed(batch, None):
            session = session_for(batch, person)
    except LoadError as error:
        report.reject(rows[0].file, None, str(error))
        return report
    totals = document_totals(batch, ExportType.SALES_INVOICES if receivables else ExportType.BILLS)
    owed_total = ZERO
    for source in rows:

        def write(row: SourceRow = source) -> str:
            if is_credit(row):
                raise LoadError(
                    _(
                        "%(what)s is a credit, not a document owed: enter it as a correcting "
                        "opening journal after the import."
                    )
                    % {"what": row.text("transaction")}
                )
            number = number_of(row)
            contact = common.contact(batch, "", row.text("contact"))
            if contact is None:
                raise LoadError(
                    _("%(contact)s isn't among the imported contacts.")
                    % {"contact": row.text("contact")}
                )
            owed = row.amount("total")
            total = max(totals.get(number.casefold(), owed), owed)
            date = row.day("date") or day
            due = row.day("due_date")
            key = number if receivables else f"{common.name_key(row.text('contact'))}:{number}"
            model: Any = Invoice if receivables else Bill
            existing = refs.target_of(model, EXTERNAL_TYPES[receivables], key)
            if existing is not None:
                link = OpeningDocument.objects.filter(
                    **({"invoice": existing} if receivables else {"bill": existing}),
                    deleted_at__isnull=True,
                ).first()
                if (
                    link is not None
                    and Decimal(link.outstanding) == owed
                    and (Decimal(existing.total) == total)
                ):
                    common.written(batch, row, existing)
                    return "skip"
                if link is not None:
                    remove_opening_document(link)
                refs.find(EXTERNAL_TYPES[receivables], key).delete()  # type: ignore[union-attr]
            with acting_as(person):
                if receivables:
                    made = add_opening_invoice(
                        session,
                        contact=contact,
                        number=number,
                        date=date,
                        total=total,
                        outstanding=owed,
                        due_date=due if due and due >= date else None,
                        reference=row.text("reference"),
                        user=person,
                    )
                else:
                    made = add_opening_bill(
                        session,
                        contact=contact,
                        supplier_invoice_no=number,
                        date=date,
                        total=total,
                        outstanding=owed,
                        due_date=due if due and due >= date else None,
                        reference=row.text("reference"),
                        user=person,
                    )
            common.link(batch, made, EXTERNAL_TYPES[receivables], key)
            common.written(batch, row, made)
            return "create" if existing is None else "update"

        if common.each(batch, report, source, write) is not None:
            owed_total += source.amount("total")
    report.totals = {"outstanding": format(owed_total, "f")}
    return report


NAMES = {True: "open_receivables", False: "open_payables"}
EXTERNAL_TYPES = {True: "opening_invoice", False: "opening_bill"}
