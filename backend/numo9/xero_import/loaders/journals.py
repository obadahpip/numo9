"""Loader — manual journals (T-01-T40), posted line by line through the C-02 posting engine.

Each Xero manual journal (its rows grouped by journal number, else narration + date) is posted
by ``ledger.services.post_journal`` as a **manual journal of journal type General**, dated and
narrated as in Xero, one line per Xero line on the account the Xero code became (debit when the
amount is positive, credit when negative), with the line's description and the Numo9 tax code
its Xero rate maps to on that date (the code is the line's label for the tax reports — the
amount is posted as Xero shows it; nothing is split off). **No contact** — Xero journals have
none; the exceptions engine (K-09) flags journal-only expenses after the import (T-01-T47).

Xero's posted-by / posted-on travel with the journal in its audit event (``xero_posted_by``,
``xero_posted_on``). Every C-02 rule applies — lock dates, closed periods, the approval
threshold of manual journals (C-04), the expense-journal toggles (C-03); a bank or cash account
the journal takes below zero is posted with the recorded reason "Imported from Xero" (the cash
guard's override, F-07: the source books say so), never silently. Journals dated before the
conversion date are in the opening balances (skipped); drafts in Xero are skipped and counted.
Re-import: a journal already linked (``ExternalRef`` ``manual_journal``) is skipped.
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.ledger.models import JournalCategory, JournalEntry, JournalType
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.orgsettings.models import LockModule

from .. import refs
from ..dryrun import LoaderReport
from ..models import ExportType, ImportBatch
from . import common
from .common import ZERO, LoadError, SourceRow

NAME = "manual_journals"
EXPORT_TYPES = (ExportType.MANUAL_JOURNALS,)
ORDER = 80
EXTERNAL_TYPE = "manual_journal"
SOURCE_TYPE = "xero_import.manual_journal"


def journal_key(row: SourceRow) -> str:
    return (
        row.text("journal_id").lower()
        or row.text("journal_number")
        or (f"{row.text('date')}:{row.text('narration')}")
    )


def grouped(batch: ImportBatch) -> list[list[SourceRow]]:
    groups: dict[str, list[SourceRow]] = defaultdict(list)
    for row in common.rows(batch, ExportType.MANUAL_JOURNALS):
        groups[journal_key(row)].append(row)
    return list(groups.values())


def override_reason() -> str:
    return str(_("Imported from Xero: the source books show this balance on this day."))


def run(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
    report = LoaderReport(NAME)
    person = common.person(batch, context)
    for file_name, row_no, reason in common.rejected_rows(batch, ExportType.MANUAL_JOURNALS):
        report.reject(file_name, row_no, reason)
    cache: dict[str, Any] = {}
    taxes: dict[str, Any] = {}
    counted = {"before_conversion": 0, "drafts": 0}
    debits = ZERO
    for rows in grouped(batch):
        header = rows[0]
        key = journal_key(header)

        def write(rows: list[SourceRow] = rows, header: SourceRow = header, key: str = key) -> str:
            nonlocal debits
            day = header.day("date")
            if day is None or day < batch.conversion_date:
                counted["before_conversion"] += 1
                return "skip"
            if header.text("status") == "draft":
                counted["drafts"] += 1
                return "skip"
            if refs.target_of(JournalEntry, EXTERNAL_TYPE, key) is not None:
                return "skip"
            lines = []
            for row in rows:
                account = common.account(batch, row.text("account_code"), cache)
                if account is None:
                    raise LoadError(
                        _("Account %(code)s isn't in the imported chart of accounts.")
                        % {"code": row.text("account_code")}
                    )
                amount = row.amount("amount")
                side = "purchase" if amount >= 0 else "sales"
                code = common.tax_code(batch, row.text("tax_rate"), day, side, taxes)
                lines.append(
                    LineSpec(
                        account=account,
                        debit=amount if amount > 0 else ZERO,
                        credit=-amount if amount < 0 else ZERO,
                        description=row.text("description") or header.text("narration"),
                        tax_code=getattr(code, "code", "") or "",
                    )
                )
            meta = {
                "xero_journal": header.text("journal_number"),
                "xero_posted_by": header.text("posted_by"),
                "xero_posted_on": header.text("posted_on"),
            }
            with common.attributed(batch, header, **meta):
                entry = post_journal(
                    JournalSpec(
                        date=day,
                        lines=lines,
                        type=JournalType.MANUAL,
                        journal_type=JournalCategory.GENERAL,
                        narration=header.text("narration")[:500],
                        source_type=SOURCE_TYPE,
                        source_id=key,
                    ),
                    organisation=batch.organisation,
                    user=person,
                    module=LockModule.GL,
                    override_reason=override_reason(),
                )
            common.link(batch, entry, EXTERNAL_TYPE, key)
            for row in rows:
                common.written(batch, row, entry)
            debits += sum((Decimal(line.debit) for line in lines), ZERO)
            return "create"

        common.each(batch, report, header, write)
    report.totals = {"debits": format(debits, "f"), **{k: str(v) for k, v in counted.items()}}
    return report
