"""Split (F-05-T07): one statement line = a matched portion + a new spend / receive line.

The classic case is a bank fee netted from a deposit: the customer paid a 1,000.00 invoice, the
bank deposited 990.00 and kept 10.00. ``split_line(line, remainder=Remainder(bank_fees),
invoices=[(invoice, 1000)])`` — in **one transaction**:

1. the line is locked and checked (``matching.lock_lines``);
2. the **matched portion** is what the targets add up to (``find.planned_total``: existing
   ledger lines signed, invoices +, bills −); at least one target is needed
   (``banking.reconcile.split_target_required``);
3. the **remainder** = line amount − matched portion, which can't be 0.00
   (``banking.reconcile.split_nothing_left`` — that's an ordinary match): it becomes a new
   **receive** (remainder > 0) or **spend** (< 0) of its absolute value on the remainder's
   account (F-01 ``record_bank_transaction``, dated like the line; tax-inclusive when tax portions
   are given, otherwise no tax; contact and description as given, reference the line's);
4. the targets are resolved as in Find & match (invoice payments created through D-05) and the
   line is matched to them **plus** the new transaction's bank line (source *split*, 1:n).

The ledger stays balanced: every document posts its own balanced journal, and the bank account
moves by exactly the statement line (e.g. +1,000.00 payment − 10.00 fee = +990.00).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.ledger.services import ACTING
from numo9.tenancy.context import org_context

from ..models import (
    BankTransaction,
    BankTransactionKind,
    ReconciliationMatch,
    ReconciliationSource,
    StatementLine,
    TaxMode,
)
from ..transactions import MoneyLine, MoneySpec, TaxPortion, record_bank_transaction
from .errors import ReconcileError
from .find import Targets, planned_total, resolve_targets
from .ledger import candidates_of_entry
from .matching import _person, lock_lines, record_match

ZERO = Decimal("0.00")


@dataclass(frozen=True)
class Remainder:
    """Where the part of the line that isn't matched goes (a ledger account; e.g. Bank fees)."""

    account: Any
    description: str = ""
    tax_code: str = ""
    taxes: Sequence[TaxPortion] = ()
    contact: Any = None


@dataclass(frozen=True)
class SplitResult:
    match: ReconciliationMatch
    transaction: BankTransaction


def split_line(
    line: StatementLine,
    *,
    remainder: Remainder,
    ledger_refs: Sequence[Any] = (),
    invoices: Sequence[tuple[Any, Any]] = (),
    bills: Sequence[tuple[Any, Any]] = (),
    user: Any = ACTING,
) -> SplitResult:
    """Split and match ``line`` (module docstring)."""
    with org_context(line.organisation), transaction.atomic():
        (locked,) = lock_lines([line])
        bank = locked.bank_account
        targets = Targets(ledger_refs, invoices, bills)
        if not (ledger_refs or invoices or bills):
            raise ReconcileError(
                _("Choose what the rest of the line matches: a transaction, invoice or bill."),
                code="banking.reconcile.split_target_required",
            )
        left = Decimal(locked.amount) - planned_total(bank, targets)
        if left == ZERO:
            raise ReconcileError(
                _("Nothing is left to split off: match the line instead."),
                code="banking.reconcile.split_nothing_left",
            )
        kind = BankTransactionKind.RECEIVE if left > ZERO else BankTransactionKind.SPEND
        reference = " ".join((locked.reference or locked.description).split())[:255]
        txn = record_bank_transaction(
            MoneySpec(
                kind=kind,
                bank_account=bank,
                date=locked.date,
                contact=remainder.contact,
                reference=reference,
                tax_mode=TaxMode.INCLUSIVE if remainder.taxes else TaxMode.NO_TAX,
                lines=[
                    MoneyLine(
                        remainder.account,
                        abs(left),
                        description=remainder.description or locked.description,
                        tax_code=remainder.tax_code,
                        taxes=tuple(remainder.taxes),
                    )
                ],
            ),
            user=_person(user),
        )
        candidates, created = resolve_targets([locked], targets, user=user, extra=left)
        candidates.extend(candidates_of_entry(bank, txn.journal_entry))
        made = record_match(
            [locked],
            candidates,
            user=user,
            source=ReconciliationSource.SPLIT,
            meta={**created, "transaction": str(txn.public_id), "remainder": f"{left:.2f}"},
        )
        return SplitResult(made, txn)
