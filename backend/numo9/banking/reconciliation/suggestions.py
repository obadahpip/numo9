"""Match suggestions for a statement line (F-05-T04; transfers F-06-T04).

``suggest(line, window=None, limit=3)`` returns the best ``Suggestion``s, highest score first.
Suggestions are only suggestions: nothing is matched until a person says OK (``matching``).

**Candidates** — the account's matchable ledger lines (``ledger``) with **the same amount to the
cent** and dated within ``window`` days of the line (the account's setting, 7 by default); for a
deposit, also the customers' open invoices whose open balance equals it (OK'ing one records the
payment, ``find``). Amounts that differ can't be matched 1:1, so they are never suggested; several
lines for one amount are Find & match's job.

**Score** (0–100, the parts are returned in ``reasons``):

==============  ====  ==========================================================================
amount          40    equal to the cent (every candidate)
date            ≤ 30  30 × (1 − days apart / (window + 1)); an invoice is compared by due date
                      and may be outside the window (0)
contact         ≤ 15  similarity (rapidfuzz ``token_set_ratio``, accents and case folded, legal
                      suffixes such as Ltd / Inc removed) of the line's payee — or description —
                      and the candidate's contact, when ≥ 50 %
reference       15    a reference of the candidate (bank-line description, transaction or
                      payment reference, invoice number) is in the line's text, or the line's
                      reference is in one of the candidate's
transfer        20    F-06-T04: the candidate is a side of a transfer and the dates are at most
                      3 days apart — a transfer outranks a payment of the same amount. Such a
                      side is suggested even when the account's window is shorter than 3 days
coded           30    the candidate is the transaction the line is already coded to (F-04)
source bonus    ≤ 20  ``SOURCE_BONUSES``: another app's postings that a bank line is expected to
                      clear within a few days — e.g. a Stripe payout (P-01-T10, reason
                      ``payout``: 20 points up to 3 days apart; such a candidate is suggested
                      even when the account's window is shorter)
==============  ====  ==========================================================================

The total is capped at 100. Ties go to the closer date, then ledger lines before invoices, then
the older journal. A ledger line appears once (no duplicate suggestions); an invoice without any
evidence besides its amount (no date, contact or reference points) is not suggested.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from rapidfuzz import fuzz

from numo9.ledger.models import JournalType
from numo9.tenancy.context import org_context

from ..models import BankTransactionStatus, StatementLine
from ..rules.conditions import fold
from .ledger import LedgerCandidate, open_ledger_lines

AMOUNT_POINTS = 40
DATE_POINTS = 30
CONTACT_POINTS = 15
REFERENCE_POINTS = 15
TRANSFER_BONUS = 20
CODED_BONUS = 30
#: F-06-T04: a transfer's sides are suggested with the bonus up to 3 days apart.
TRANSFER_DAYS = 3
CONTACT_THRESHOLD = 50
#: ``source_type`` → (reason, points, days): a candidate posted by that source and at most
#: ``days`` from the line gets ``points`` under ``reason`` (P-01-T10 registers Stripe payouts).
SOURCE_BONUSES: dict[str, tuple[str, int, int]] = {}
LEGAL_SUFFIXES = re.compile(
    r"\b(ltd|ltee|limited|inc|incorporated|corp|corporation|co|llc|llp|lp|enr|senc)\b\.?"
)


@dataclass(frozen=True)
class Suggestion:
    kind: str  # "ledger" | "invoice"
    score: int
    amount: Decimal
    date: dt.date
    days: int
    reasons: dict[str, int] = field(default_factory=dict)
    ledger: LedgerCandidate | None = None
    invoice: Any = None

    def as_dict(self) -> dict[str, Any]:
        body: dict[str, Any] = {
            "kind": self.kind,
            "score": self.score,
            "reasons": self.reasons,
            "amount": f"{self.amount:.2f}",
            "date": self.date.isoformat(),
            "days_apart": self.days,
        }
        if self.ledger is not None:
            body["ledger_line"] = self.ledger.as_dict()
        if self.invoice is not None:
            invoice = self.invoice
            body["invoice"] = {
                "id": str(invoice.public_id),
                "number": invoice.number,
                "contact": invoice.contact.display_name,
                "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
                "open_balance": f"{self.amount:.2f}",
            }
        return body


def _name(text: str) -> str:
    return " ".join(LEGAL_SUFFIXES.sub(" ", fold(text)).split())


def contact_points(line: StatementLine, contact: str) -> int:
    """The contact part of the score (module docstring)."""
    said = _name(line.payee or line.description)
    known = _name(contact)
    if not said or not known:
        return 0
    ratio = fuzz.token_set_ratio(said, known)
    return round(CONTACT_POINTS * ratio / 100) if ratio >= CONTACT_THRESHOLD else 0


def reference_points(line: StatementLine, texts: tuple[str, ...] | list[str]) -> int:
    """The reference part of the score (module docstring)."""
    haystack = fold(f"{line.description} {line.reference} {line.payee}")
    own = fold(line.reference)
    for text in texts:
        folded = fold(text)
        if len(folded) >= 3 and folded in haystack:
            return REFERENCE_POINTS
        if len(own) >= 3 and own in folded:
            return REFERENCE_POINTS
    return 0


def date_points(days: int, window: int) -> int:
    if days > window:
        return 0
    return round(DATE_POINTS * (1 - days / (window + 1)))


def _coded_source(line: StatementLine) -> str | None:
    txn = line.bank_transaction
    if txn is None or txn.status != BankTransactionStatus.POSTED:
        return None
    return str(txn.public_id)


def _ledger_suggestions(line: StatementLine, window: int) -> list[Suggestion]:
    amount = Decimal(line.amount)
    coded = _coded_source(line)
    reach = max(window, TRANSFER_DAYS, *(days for _r, _p, days in SOURCE_BONUSES.values()))
    found = []
    for candidate in open_ledger_lines(
        line.bank_account,
        date_from=line.date - dt.timedelta(days=reach),
        date_to=line.date + dt.timedelta(days=reach),
        amount=amount,
    ):
        days = abs((candidate.date - line.date).days)
        is_transfer = candidate.journal_type == JournalType.TRANSFER
        bonus = SOURCE_BONUSES.get(candidate.source_type)
        in_bonus = bonus is not None and days <= bonus[2]
        if days > window and not (is_transfer and days <= TRANSFER_DAYS) and not in_bonus:
            continue
        reasons = {"amount": AMOUNT_POINTS, "date": date_points(days, window)}
        points = contact_points(line, candidate.contact)
        if points:
            reasons["contact"] = points
        if reference_points(line, candidate.texts):
            reasons["reference"] = REFERENCE_POINTS
        if is_transfer and days <= TRANSFER_DAYS:
            reasons["transfer"] = TRANSFER_BONUS
        if coded is not None and candidate.source_id == coded:
            reasons["coded"] = CODED_BONUS
        if bonus is not None and in_bonus:
            reasons[bonus[0]] = bonus[1]
        found.append(
            Suggestion(
                kind="ledger",
                score=min(100, sum(reasons.values())),
                amount=amount,
                date=candidate.date,
                days=days,
                reasons=reasons,
                ledger=candidate,
            )
        )
    return found


def _invoice_suggestions(line: StatementLine, window: int) -> list[Suggestion]:
    from numo9.sales.allocations import OPEN_STATUSES, open_balance
    from numo9.sales.models import Invoice

    amount = Decimal(line.amount)
    if amount <= 0:
        return []
    found = []
    rows = Invoice.objects.filter(
        status__in=OPEN_STATUSES, deleted_at__isnull=True, total__gte=amount
    ).select_related("contact")
    for invoice in rows:
        if open_balance(invoice) != amount:
            continue
        due = invoice.due_date or invoice.date
        days = abs((due - line.date).days)
        reasons = {"amount": AMOUNT_POINTS}
        if date_points(days, window):
            reasons["date"] = date_points(days, window)
        points = contact_points(line, invoice.contact.display_name)
        if points:
            reasons["contact"] = points
        if invoice.number and reference_points(line, [invoice.number]):
            reasons["reference"] = REFERENCE_POINTS
        if len(reasons) == 1:
            continue
        found.append(
            Suggestion(
                kind="invoice",
                score=min(100, sum(reasons.values())),
                amount=amount,
                date=due,
                days=days,
                reasons=reasons,
                invoice=invoice,
            )
        )
    return found


def _order(item: Suggestion) -> tuple[Any, ...]:
    number = item.ledger.number or 0 if item.ledger else 0
    return (-item.score, item.days, item.kind != "ledger", number)


def suggest(line: StatementLine, *, window: int | None = None, limit: int = 3) -> list[Suggestion]:
    """The best suggestions for ``line`` (module docstring); [] for a reconciled line."""
    with org_context(line.organisation):
        if line.reconciled:
            return []
        days = line.bank_account.reconciliation_date_window if window is None else window
        found = _ledger_suggestions(line, days) + _invoice_suggestions(line, days)
        found.sort(key=_order)
        return found[:limit]
