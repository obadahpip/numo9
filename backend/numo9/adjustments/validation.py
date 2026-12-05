"""Adjustment validation (K-10-T04): may this adjustment post?

``validate_adjustment(adjustment)`` builds the manual journal the adjustment would become
(``journal_spec``: its date, type Adjusting / Reclass / Tax adjustment, every line in the
adjustment's book, narration "AJE-n · description", source = the adjustment) and runs the
ledger's own rules on it — the same code the posting service runs, so an adjustment that passes
here fails at posting only on what depends on the moment (lock dates, approval, cash):

- **balanced** in every book it touches — ``validate_journal`` (C-02-T06):
  ``ledger.journal.unbalanced`` "Debits 120.00 ≠ credits 100.00 in the accounting book
  (difference 20.00)"; at least two lines, each a debit or a credit, valid amounts;
- **accounts active** — one of the organisation's accounts, not archived, not a parent
  (``ledger.account.archived`` / ``ledger.account.not_leaf``, C-01 ``assert_postable``);
- **book rules** of K-07 (``numo9.ledger.policy.type_rules``): a Tax adjustment posts to the tax
  book only (``ledger.journal.tax_adjustment_book``), never to a bank account, and each of its P&L
  lines names its Schedule 1 category (``ledger.journal.tax_category_required``); a tax-only
  adjustment must be a Tax adjustment (``ledger.journal.tax_book_type``).

Any problem raises ``AdjustmentInvalid`` listing **every** problem (code + message);
``problems(adjustment)`` returns them as ``[{"code", "message"}]`` for the screen (empty = ready
to post). A draft with problems can still be saved; it can't be posted.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError

from numo9.ledger.models import JournalType, LedgerError
from numo9.ledger.policy import Problems, type_rules
from numo9.ledger.validation import JournalSpec, LineSpec, ValidatedJournal, validate_journal

from .models import ProposedAdjustment

#: The source of an adjustment's journal (``JournalEntry.source_type``).
SOURCE_TYPE = "adjustments.proposedadjustment"


class AdjustmentInvalid(LedgerError):
    """The adjustment can't post; ``error_list`` has every problem."""


def narration(adjustment: ProposedAdjustment) -> str:
    text = (adjustment.description or "").strip()
    return f"{adjustment.label} · {text}" if text else adjustment.label


def journal_spec(adjustment: ProposedAdjustment) -> JournalSpec:
    """The manual journal the adjustment becomes: every line in the adjustment's book."""
    lines: Any = adjustment.lines.order_by("line_no").select_related("account")
    return JournalSpec(
        date=adjustment.date,
        type=JournalType.MANUAL,
        journal_type=adjustment.journal_type,
        narration=narration(adjustment),
        source_type=SOURCE_TYPE,
        source_id=str(adjustment.public_id),
        lines=tuple(
            LineSpec(
                account=line.account,
                debit=line.debit,
                credit=line.credit,
                book=adjustment.book,
                description=line.description,
                tax_category=line.tax_category_id,
            )
            for line in lines
        ),
    )


def validate_adjustment(adjustment: ProposedAdjustment) -> ValidatedJournal:
    """Every posting rule that doesn't depend on the moment (module docstring)."""
    spec = journal_spec(adjustment)
    try:
        checked = validate_journal(spec, adjustment.organisation)
    except ValidationError as error:
        raise AdjustmentInvalid(error.error_list) from None
    found = Problems()
    type_rules(checked, found, caller=None)
    if found.errors:
        raise AdjustmentInvalid(found.errors)
    return checked


def problems(adjustment: ProposedAdjustment) -> list[dict[str, str]]:
    """``[{"code", "message"}]`` — empty when the adjustment may post."""
    try:
        validate_adjustment(adjustment)
    except AdjustmentInvalid as error:
        return [
            {"code": item.code or "adjustments.invalid", "message": " ".join(item.messages)}
            for item in error.error_list
        ]
    return []
