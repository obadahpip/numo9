"""Create from line (F-05-T08): record the transaction a statement line is, matched at once.

``create_from_line(line, rule=None, coding=None, transfer_account=None, user=...)`` — in **one
transaction**, the line locked and checked (``matching.lock_lines``), with **one** of:

- ``rule`` — a bank rule (F-04) codes the line (``rules.apply.code_line``: the rule's allocations,
  contact and reference; the rule's own guards apply — not Uncoded, already coded, locked period
  → ``banking.rule.line_*``); a draft coding is posted at once (``confirm_line``). When the line
  already carries a draft of that rule, it is posted;
- ``coding`` — manual coding (``Coding``: money lines, contact, reference, tax mode — tax
  inclusive by default, since the bank's amount includes the tax): a spend for money out, a receive
  for money in (F-01 ``record_bank_transaction``) dated like the line; the line is linked to it
  (Coded);
- ``transfer_account`` — a transfer (F-06 ``record_transfer``) between the line's account and the
  other one: money out of the line's account goes *to* the other account, money in comes *from*
  it; the line is matched to the transfer's side on its own account;
- nothing — the line's existing coding: a draft left by a rule is posted, a posted transaction is
  used; a line without either is refused (``banking.reconcile.coding_required``).

Then the line is matched to the new transaction's bank line (source *create*). The transaction
must total the line to the cent — otherwise 422 ``banking.reconcile.difference`` and nothing is
written (the transaction is rolled back with the match).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.ledger.services import ACTING
from numo9.tenancy.context import org_context

from ..models import (
    BankAccount,
    BankRule,
    BankTransaction,
    BankTransactionKind,
    BankTransactionStatus,
    BankTransfer,
    ReconciliationMatch,
    ReconciliationSource,
    StatementLine,
    StatementLineStatus,
    TaxMode,
)
from ..transactions import MoneyLine, MoneySpec, record_bank_transaction
from .errors import ReconcileError
from .ledger import candidates_of_entry
from .matching import _person, lock_lines, record_match


@dataclass(frozen=True)
class Coding:
    lines: Sequence[MoneyLine]
    contact: Any = None
    reference: str = ""
    tax_mode: str = TaxMode.INCLUSIVE


@dataclass(frozen=True)
class CreateResult:
    match: ReconciliationMatch
    transaction: BankTransaction | None = None
    transfer: BankTransfer | None = None
    created: dict[str, Any] = field(default_factory=dict)


def _refresh(line: StatementLine) -> StatementLine:
    found: StatementLine = (
        StatementLine._base_manager.select_related("bank_account__gl_account", "bank_transaction")
        .filter(pk=line.pk)
        .get()
    )
    return found


def _by_rule(line: StatementLine, rule: BankRule, user: Any) -> BankTransaction:
    from ..rules.apply import code_line, confirm_line

    txn = line.bank_transaction
    if txn is not None and txn.status == BankTransactionStatus.DRAFT:
        if line.applied_rule_id != rule.pk:
            raise ReconcileError(
                _("This line already has a draft coding from another rule: post or revert it."),
                code="banking.reconcile.line_has_draft",
                status=409,
            )
        return confirm_line(line, user=user)
    made = code_line(line, rule, user=user)
    if made.status == BankTransactionStatus.DRAFT:
        return confirm_line(line, user=user)
    return made


def _by_coding(line: StatementLine, coding: Coding, user: Any) -> BankTransaction:
    if line.bank_transaction_id is not None:
        raise ReconcileError(
            _("This line is already coded: match it to its transaction or revert the coding."),
            code="banking.reconcile.line_coded",
            status=409,
        )
    kind = BankTransactionKind.SPEND if line.amount < 0 else BankTransactionKind.RECEIVE
    reference = coding.reference or line.reference or line.payee or line.description
    txn = record_bank_transaction(
        MoneySpec(
            kind=kind,
            bank_account=line.bank_account,
            date=line.date,
            lines=list(coding.lines),
            contact=coding.contact,
            reference=" ".join(reference.split())[:255],
            tax_mode=coding.tax_mode,
        ),
        user=user,
    )
    StatementLine._base_manager.filter(pk=line.pk).update(
        bank_transaction=txn, status=StatementLineStatus.CODED, updated_at=timezone.now()
    )
    return txn


def _existing(line: StatementLine, user: Any) -> BankTransaction:
    from ..rules.apply import confirm_line

    txn = line.bank_transaction
    if txn is None or txn.status == BankTransactionStatus.VOIDED:
        raise ReconcileError(
            _("Choose a rule, code the line or choose the account of a transfer."),
            code="banking.reconcile.coding_required",
        )
    if txn.status == BankTransactionStatus.DRAFT:
        return confirm_line(line, user=user)
    return txn


def _transfer(line: StatementLine, other: BankAccount, user: Any) -> BankTransfer:
    from ..transfers import record_transfer

    own = line.bank_account
    source, target = (own, other) if line.amount < 0 else (other, own)
    reference = line.reference or line.description or line.payee
    return record_transfer(
        source,
        target,
        date=line.date,
        amount=abs(Decimal(line.amount)),
        reference=reference,
        user=user,
    )


def create_from_line(
    line: StatementLine,
    *,
    rule: BankRule | None = None,
    coding: Coding | None = None,
    transfer_account: BankAccount | None = None,
    user: Any = ACTING,
) -> CreateResult:
    """Record what the line is and match it (module docstring)."""
    if sum(x is not None for x in (rule, coding, transfer_account)) > 1:
        raise ReconcileError(
            _("Create from a rule, a coding or a transfer — one of them."),
            code="banking.reconcile.create_one_way",
        )
    person = _person(user)
    with org_context(line.organisation), transaction.atomic():
        (locked,) = lock_lines([line])
        bank = locked.bank_account
        txn: BankTransaction | None = None
        moved: BankTransfer | None = None
        if transfer_account is not None:
            moved = _transfer(locked, transfer_account, person)
            entry = moved.journal_entry
        else:
            if rule is not None:
                txn = _by_rule(locked, rule, person)
            elif coding is not None:
                txn = _by_coding(locked, coding, person)
            else:
                txn = _existing(locked, person)
            entry = txn.journal_entry
        fresh = _refresh(locked)
        made = record_match(
            [fresh],
            candidates_of_entry(bank, entry),
            user=person,
            source=ReconciliationSource.CREATE,
            meta={
                "transaction": str(txn.public_id) if txn else "",
                "transfer": str(moved.public_id) if moved else "",
                "rule": str(rule.public_id) if rule else "",
            },
        )
        line.refresh_from_db()
        return CreateResult(made, txn, moved)
