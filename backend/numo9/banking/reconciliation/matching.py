"""Matching statement lines to ledger lines (F-05-T05) and unreconciling (F-05-T09).

``match(lines, ledger_refs, user=..., source=...)`` — in **one transaction**:

1. the statement lines are locked (``SELECT … FOR UPDATE``) and checked: at least one, all of the
   same bank account, which reconciles (``banking.reconcile.disabled``, 409), none ignored
   (``banking.reconcile.line_ignored``) or already reconciled (``banking.reconcile.line_matched``,
   409);
2. the ledger lines are resolved and checked (``ledger.resolve_ledger_refs``: on the account,
   posted, not reversed, not matched — 409);
3. the shape is one of **1:1**, **1:n** (one deposit paying three invoices; a split) or **n:1**
   (several statement lines for one ledger line); n:m is refused
   (``banking.reconcile.many_to_many``) and so is an empty side;
4. both sides total the same **to the cent**, otherwise 422 ``banking.reconcile.difference`` with
   ``difference`` = statement total − ledger total (and both totals) in ``params``;
5. the ``ReconciliationMatch`` and its items are written, the lines become **Matched** with
   ``reconciled`` set, and the audit event ``banking.reconciliation.matched`` lists both sides.

Two people matching the same line at once: the row locks serialise them and the partial unique
indexes (one active match per statement line / journal line) refuse whatever slips through —
reported as 409 ``banking.reconcile.line_matched``.

``unreconcile(match, reason, user)`` — see the function.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from decimal import Decimal
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.audit.service import record as audit
from numo9.ledger.services import ACTING
from numo9.tenancy.context import org_context

from ..models import (
    BankAccount,
    BankTransactionStatus,
    ReconciliationLedgerItem,
    ReconciliationMatch,
    ReconciliationMatchKind,
    ReconciliationSource,
    ReconciliationStatementItem,
    StatementLine,
    StatementLineStatus,
)
from .errors import ReconcileError
from .ledger import LedgerCandidate, resolve_ledger_refs
from .settings import require_enabled

ZERO = Decimal("0.00")


def _person(user: Any) -> Any:
    from numo9.orgsettings.locks import acting_user

    person = acting_user() if user is ACTING else user
    return person if getattr(person, "is_authenticated", False) else None


def money(value: Decimal) -> str:
    return f"{Decimal(value):.2f}"


def lock_lines(lines: Iterable[StatementLine]) -> list[StatementLine]:
    """The statement lines, locked, checked as one side of a match (module docstring 1)."""
    keys: list[int] = [line.pk for line in lines]
    if not keys:
        raise ReconcileError(
            _("Choose at least one statement line."), code="banking.reconcile.lines_required"
        )
    if len(set(keys)) != len(keys):
        raise ReconcileError(
            _("The same statement line is given twice."), code="banking.reconcile.line_twice"
        )
    locked = list(
        StatementLine._base_manager.select_for_update(of=("self",))
        .select_related("bank_account__gl_account", "bank_account__organisation")
        .filter(pk__in=keys)
        .order_by("date", "pk")
    )
    if len(locked) != len(keys):
        raise ReconcileError(
            _("That statement line doesn't exist."), code="banking.reconcile.line_unknown"
        )
    if len({line.bank_account_id for line in locked}) != 1:
        raise ReconcileError(
            _("Statement lines of one bank account are matched together."),
            code="banking.reconcile.lines_mixed_accounts",
        )
    require_enabled(locked[0].bank_account)
    for line in locked:
        if line.status == StatementLineStatus.IGNORED:
            raise ReconcileError(
                _("The statement line of %(date)s (%(amount)s) is ignored: it can't be matched."),
                code="banking.reconcile.line_ignored",
                params={"date": line.date.isoformat(), "amount": money(line.amount)},
            )
        if line.reconciled:
            raise ReconcileError(
                _("The statement line of %(date)s (%(amount)s) is already reconciled."),
                code="banking.reconcile.line_matched",
                status=409,
                params={"date": line.date.isoformat(), "amount": money(line.amount)},
            )
    return locked


def _kind(lines: int, ledger: int) -> str:
    if ledger == 0:
        raise ReconcileError(
            _("Choose at least one ledger transaction to match."),
            code="banking.reconcile.ledger_required",
        )
    if lines > 1 and ledger > 1:
        raise ReconcileError(
            _(
                "Match one statement line to several transactions, or several lines to one "
                "transaction — not several to several."
            ),
            code="banking.reconcile.many_to_many",
        )
    if lines == 1 and ledger == 1:
        return ReconciliationMatchKind.ONE_TO_ONE
    return (
        ReconciliationMatchKind.ONE_TO_MANY if lines == 1 else ReconciliationMatchKind.MANY_TO_ONE
    )


def check_totals(statement_total: Decimal, ledger_total: Decimal) -> None:
    """Both sides equal to the cent, or 422 with the difference (module docstring 4)."""
    difference = Decimal(statement_total) - Decimal(ledger_total)
    if difference != ZERO:
        raise ReconcileError(
            _(
                "The statement lines total %(statement)s and the transactions %(ledger)s: "
                "a difference of %(difference)s. Matched amounts must be equal to the cent."
            ),
            code="banking.reconcile.difference",
            status=422,
            params={
                "statement": money(statement_total),
                "ledger": money(ledger_total),
                "difference": money(difference),
            },
        )


def record_match(
    lines: Sequence[StatementLine],
    candidates: Sequence[LedgerCandidate],
    *,
    user: Any = ACTING,
    source: str = ReconciliationSource.MATCH,
    meta: dict[str, Any] | None = None,
) -> ReconciliationMatch:
    """Write a match of locked, checked ``lines`` (``lock_lines``) and resolved ``candidates``
    — steps 3 to 5 of the module docstring. The building block of find, split and create."""
    kind = _kind(len(lines), len(candidates))
    total = sum((Decimal(line.amount) for line in lines), ZERO)
    check_totals(total, sum((c.amount for c in candidates), ZERO))
    bank: BankAccount = lines[0].bank_account
    organisation = bank.organisation
    person = _person(user)
    try:
        with transaction.atomic():
            match = ReconciliationMatch(
                organisation=organisation,
                bank_account=bank,
                kind=kind,
                source=source,
                total=total,
                date=max(line.date for line in lines),
                matched_by=person,
                created_by=person,
            )
            match.save()
            ReconciliationStatementItem.objects.bulk_create(
                ReconciliationStatementItem(
                    organisation=organisation,
                    match=match,
                    statement_line=line,
                    amount=line.amount,
                )
                for line in lines
            )
            ReconciliationLedgerItem.objects.bulk_create(
                ReconciliationLedgerItem(
                    organisation=organisation,
                    match=match,
                    entry_id=c.entry_id,
                    line_id=c.line_id,
                    line_no=c.line_no,
                    amount=c.amount,
                )
                for c in candidates
            )
    except IntegrityError:
        raise ReconcileError(
            _("Someone matched one of these lines a moment ago. Refresh and try again."),
            code="banking.reconcile.line_matched",
            status=409,
        ) from None
    StatementLine._base_manager.filter(pk__in=[line.pk for line in lines]).update(
        reconciled=True, status=StatementLineStatus.MATCHED, updated_at=timezone.now()
    )
    for line in lines:
        line.reconciled, line.status = True, StatementLineStatus.MATCHED
    audit(
        "banking.reconciliation.matched",
        obj=match,
        meta={
            "bank_account": str(bank.public_id),
            "kind": kind,
            "source": source,
            "total": money(total),
            "statement_lines": [str(line.public_id) for line in lines],
            "ledger_lines": [c.ref for c in candidates],
            **(meta or {}),
        },
        actor=person,
    )
    return match


def match(
    lines: Iterable[StatementLine],
    ledger_refs: Iterable[Any],
    *,
    user: Any = ACTING,
    source: str = ReconciliationSource.MATCH,
) -> ReconciliationMatch:
    """Match statement lines to journal lines (module docstring). ``ledger_refs``: ``LedgerRef``,
    ``"<journal id>:<line no>"`` or ``{"entry", "line"}``."""
    items = list(lines)
    if not items:
        raise ReconcileError(
            _("Choose at least one statement line."), code="banking.reconcile.lines_required"
        )
    organisation = getattr(items[0], "organisation", None)
    with org_context(organisation), transaction.atomic():
        locked = lock_lines(items)
        candidates = resolve_ledger_refs(locked[0].bank_account, ledger_refs)
        return record_match(locked, candidates, user=user, source=source)


def line_status_after_unmatch(line: StatementLine) -> str:
    """Coded when the line keeps a posted transaction (F-04), Uncoded otherwise."""
    txn = line.bank_transaction
    if txn is not None and txn.status == BankTransactionStatus.POSTED:
        return StatementLineStatus.CODED
    return StatementLineStatus.UNCODED
