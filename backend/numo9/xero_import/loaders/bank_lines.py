"""Loader — bank transactions from the account transactions export (T-01-T41): spend money,
receive money and transfers, never counted twice.

The account transactions report lists each transaction under **every** account it touches.
Its rows are grouped back into transactions (date, source, reference, description, contact) and
each group from the conversion date on is loaded by its source:

- **Spend Money / Receive Money** → ``banking.transactions.record_bank_transaction`` (F-01): the
  bank account is the group's bank-account row; every other row is a line on the account it
  names, and the rows on Xero's 820 Sales Tax are the tax — given to F-01 as **tax portions of
  exactly Xero's amount** (ITC receivable on a spend, GST/HST payable on a receipt) on the
  largest line, so nothing is recalculated and the bank total is Xero's;
- **Bank Transfer** → ``banking.transfers.record_transfer`` between the two bank accounts;
- **already imported** — invoices, credit notes, bills, their payments, overpayments,
  prepayments and manual journals are loaded by their own loaders (T-01-T36 … T40): their rows
  here are **not** loaded again (``totals.already_imported``);
- **duplicates** — a spend / receive / transfer whose bank-account line is already in the
  ledger from another source (same account, date, amount and reference: e.g. entered in Numo9
  before the import) is skipped and listed (``totals.duplicates``);
- any other source (expense claims…) is rejected with its name.

A bank account taken below zero posts with the recorded override reason ("Imported from Xero"),
as manual journals do. Re-import: a transaction already linked (``ExternalRef`` ``bank_line``) is
skipped.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.banking.models import BankTransaction, BankTransfer
from numo9.banking.transactions import MoneyLine, MoneySpec, TaxPortion, record_bank_transaction
from numo9.banking.transfers import record_transfer
from numo9.ledger.models import JournalLine, SystemRole

from .. import refs
from ..dryrun import LoaderReport
from ..models import ExportType, ImportBatch
from . import common
from .banks import bank_for
from .common import ZERO, LoadError, SourceRow
from .journals import override_reason

NAME = "bank_lines"
EXPORT_TYPES = (ExportType.ACCOUNT_TRANSACTIONS,)
ORDER = 90
EXTERNAL_TYPE = "bank_line"
SALES_TAX = "820"
LOADED_ELSEWHERE = frozenset(
    {
        "manual journal",
        "receivable invoice",
        "payable invoice",
        "receivable credit note",
        "payable credit note",
        "receivable payment",
        "payable payment",
        "receivable overpayment",
        "payable overpayment",
        "receivable prepayment",
        "payable prepayment",
        "sales invoice",
        "bill",
    }
)


def group_key(row: SourceRow) -> tuple[str, ...]:
    return (
        row.text("date"),
        row.text("source").casefold(),
        row.text("reference"),
        row.text("description"),
        row.text("contact"),
    )


def amount_of(row: SourceRow) -> Decimal:
    return row.amount("debit") - row.amount("credit")


def _duplicate(account: Any, day: Any, amount: Decimal, reference: str) -> bool:
    """A line already in the ledger on this bank account (not from this import)."""
    lines = JournalLine.objects.filter(account=account, entry__date=day, entry__status="posted")
    lines = lines.filter(debit=amount) if amount > 0 else lines.filter(credit=-amount)
    from ..models import ExternalRef

    ours = set(
        ExternalRef.objects.filter(external_type=EXTERNAL_TYPE).values_list("target_id", flat=True)
    )
    for line in lines.select_related("entry"):
        entry = line.entry
        if (
            reference
            and reference not in (entry.narration or "")
            and reference not in (line.description or "")
        ):
            continue
        source = (
            BankTransaction.objects.filter(journal_entry=entry).first()
            or BankTransfer.objects.filter(journal_entry=entry).first()
        )
        if source is None or str(source.public_id) not in ours:
            return True
    return False


def _money(batch: ImportBatch, rows: list[SourceRow], person: Any, cache: dict[str, Any]) -> Any:
    banks: list[tuple[Any, Decimal, SourceRow]] = []
    lines: list[tuple[Any, Decimal, SourceRow]] = []
    tax = ZERO
    for row in rows:
        code = row.text("account_code")
        if code == SALES_TAX:
            tax += amount_of(row)
            continue
        account = common.account(batch, code, cache)
        if account is None:
            raise LoadError(
                _("Account %(code)s isn't in the imported chart of accounts.") % {"code": code}
            )
        (banks if account.is_bank else lines).append((account, amount_of(row), row))
    if len(banks) != 1 or not lines:
        raise LoadError(
            _(
                "This %(source)s isn't complete in the export (its bank line and the lines it "
                "was coded to): export the account transactions of every account."
            )
            % {"source": rows[0].text("source")}
        )
    bank_account, bank_amount, _row = banks[0]
    spend = bank_amount < 0
    sign = 1 if spend else -1  # lines: debit positive on a spend, credit positive on a receipt
    money_lines = [
        MoneyLine(account=a, amount=sign * amount, description=r.text("description")[:255])
        for a, amount, r in lines
    ]
    tax_amount = sign * tax
    if tax_amount:
        biggest = max(range(len(money_lines)), key=lambda i: money_lines[i].amount)
        role = SystemRole.ITC_RECEIVABLE if spend else SystemRole.GST_HST_PAYABLE
        line = money_lines[biggest]
        money_lines[biggest] = MoneyLine(
            account=line.account,
            amount=line.amount,
            description=line.description,
            taxes=(TaxPortion(role=role, amount=tax_amount),),
        )
    contact = (
        common.contact(batch, "", rows[0].text("contact")) if rows[0].text("contact") else None
    )
    bank = bank_for(bank_account, user=person)
    if bank is None:  # a bank-type account always gets its profile
        raise LoadError(_("%(account)s isn't a bank account.") % {"account": str(bank_account)})
    return record_bank_transaction(
        MoneySpec(
            kind="spend" if spend else "receive",
            bank_account=bank,
            date=rows[0].day("date") or batch.conversion_date,
            lines=money_lines,
            contact=contact,
            reference=(rows[0].text("reference") or rows[0].text("description"))[:255],
            tax_mode="exclusive",
        ),
        user=person,
        override_reason=override_reason(),
    )


def _transfer(batch: ImportBatch, rows: list[SourceRow], person: Any, cache: dict[str, Any]) -> Any:
    sides = [(common.account(batch, r.text("account_code"), cache), amount_of(r)) for r in rows]
    banks = [(a, amount) for a, amount in sides if a is not None and a.is_bank]
    source = [a for a, amount in banks if amount < 0]
    target = [a for a, amount in banks if amount > 0]
    if len(source) != 1 or len(target) != 1:
        raise LoadError(
            _("This transfer isn't complete in the export: both bank accounts must be in it.")
        )
    return record_transfer(
        bank_for(source[0], user=person),  # type: ignore[arg-type]
        bank_for(target[0], user=person),  # type: ignore[arg-type]
        date=rows[0].day("date") or batch.conversion_date,
        amount=max(amount for _a, amount in banks),
        reference=(rows[0].text("reference") or rows[0].text("description"))[:255],
        user=person,
        override_reason=override_reason(),
    )


def run(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
    report = LoaderReport(NAME)
    person = common.person(batch, context)
    cache: dict[str, Any] = {}
    groups: dict[tuple[str, ...], list[SourceRow]] = defaultdict(list)
    for row in common.rows(batch, ExportType.ACCOUNT_TRANSACTIONS):
        day = row.day("date")
        if day is not None and day >= batch.conversion_date:
            groups[group_key(row)].append(row)
    seen: Counter[str] = Counter()
    counted = {"already_imported": 0}
    duplicates: list[dict[str, Any]] = []
    for key, rows in groups.items():
        source = key[1]
        header = rows[0]
        if source in LOADED_ELSEWHERE:
            counted["already_imported"] += 1
            continue
        banked = [
            r
            for r in rows
            if (a := common.account(batch, r.text("account_code"), cache)) and a.is_bank
        ]
        if not banked:
            continue  # not a bank transaction (e.g. a Xero system entry): nothing to load
        anchor = banked[0]
        base = "|".join((anchor.text("account_code"), *key, format(amount_of(anchor), "f")))
        seen[base] += 1
        ref_key = f"{base}#{seen[base]}"

        def write(
            rows: list[SourceRow] = rows,
            source: str = source,
            anchor: SourceRow = anchor,
            ref_key: str = ref_key,
        ) -> str:
            model: Any = BankTransfer if source == "bank transfer" else BankTransaction
            if refs.target_of(model, EXTERNAL_TYPE, ref_key) is not None:
                return "skip"
            account = common.account(batch, anchor.text("account_code"), cache)
            if _duplicate(account, anchor.day("date"), amount_of(anchor), anchor.text("reference")):
                duplicates.append({**anchor.where, "reference": anchor.text("reference")})
                return "skip"
            if source in ("spend money", "receive money"):
                made = _money(batch, rows, person, cache)
            elif source == "bank transfer":
                made = _transfer(batch, rows, person, cache)
            else:
                raise LoadError(
                    _("%(source)s lines can't be imported from the account transactions.")
                    % {"source": anchor.text("source")}
                )
            common.link(batch, made, EXTERNAL_TYPE, ref_key)
            for row in rows:
                common.written(batch, row, made)
            return "create"

        common.each(batch, report, header, write)
    report.totals = {
        **{k: str(v) for k, v in counted.items()},
        "duplicates": duplicates,  # type: ignore[dict-item]
    }
    return report
