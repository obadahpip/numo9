"""Tax-adjustment suggestions for the finance reports (FN-05-T09, wireframe FN-05.3).

Not-deductible **penalty interest** (FN-04: ``SupplierInterest.non_deductible``, posted to the
penalty account) is an expense of the accounting book that the tax book must not deduct (T2
Schedule 1 line 128, fines and penalties). FN-05 never posts it: it **suggests** the K-07
tax-adjustment journal and creates it as a **draft** a person reviews and posts.

- ``penalty_suggestion(organisation, date_from, date_to)`` → ``Suggestion``: the not-deductible
  interest of the period (FN-04 ``non_deductible_interest``: per interest bill, base currency), the
  account it was posted to (the mapped penalty account, else interest expense), the journal lines
  the adjustment would have, and the draft or posted journal already made for the same period
  (``existing``) — so it is never created twice;
- ``create_penalty_draft(organisation, date_from, date_to, user=…)`` → ``(entry, created)``: a
  draft journal (C-02 ``save_draft``) dated ``date_to``, journal type *Tax adjustment*, every line
  in the **tax book**: Dr Retained earnings / Cr the penalty account with the tax adjustment
  category ``fines_penalties``; source ``finance.tax_adjustment`` / ``penalty:<from>:<to>``;
  audited ``finance.tax_adjustment.drafted``. When a draft or posted journal of the same source
  exists it is returned (``created`` False); nothing to adjust is refused
  (``finance.tax_adjustment.nothing``), as is a chart without a retained-earnings account.

Once posted, the tax book's interest is the accounting book's less exactly the adjustment: the
interest report shows it in its "Tax adjustments (K-07)" row and the credit-terms report as a
one-book line — the reports never compute a second figure (ADR-0008 §2). The report services all
take ``book`` (``accounting`` / ``tax``) and read the ledger through the K-07 query layer.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

ZERO = Decimal("0.00")
SOURCE_TYPE = "finance.tax_adjustment"
CATEGORY = "fines_penalties"


class SuggestionRefused(ValueError):
    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass
class Suggestion:
    date_from: dt.date
    date_to: dt.date
    amount: Decimal
    rows: list[dict[str, Any]]
    account: Any = None
    offset: Any = None
    existing: Any = None
    lines: list[dict[str, Any]] = field(default_factory=list)

    @property
    def source_id(self) -> str:
        return source_id(self.date_from, self.date_to)

    def as_dict(self) -> dict[str, Any]:
        existing = self.existing
        return {
            "kind": "penalty_interest",
            "date_from": self.date_from.isoformat(),
            "date_to": self.date_to.isoformat(),
            "amount": f"{self.amount:.2f}",
            "bills": [{**row, "amount": f"{row['amount']:.2f}"} for row in self.rows],
            "account": None if self.account is None else self.account.code,
            "category": CATEGORY,
            "schedule1_line": "128",
            "lines": list(self.lines),
            "existing": None
            if existing is None
            else {
                "id": str(existing.public_id),
                "number": existing.number,
                "status": existing.status,
                "date": existing.date.isoformat(),
            },
        }


def source_id(date_from: dt.date, date_to: dt.date) -> str:
    return f"penalty:{date_from.isoformat()}:{date_to.isoformat()}"


def _accounts(organisation: Any) -> tuple[Any, Any]:
    from numo9.finance.credit_accounts import INTEREST_EXPENSE, PENALTY, account_for
    from numo9.ledger.models import Account

    with org_context(organisation):
        account = account_for(organisation, PENALTY) or account_for(organisation, INTEREST_EXPENSE)
        offset = (
            Account.objects.filter(subtype="retained_earnings", deleted_at__isnull=True)
            .order_by("code")
            .first()
        )
    return account, offset


def _existing(organisation: Any, date_from: dt.date, date_to: dt.date) -> Any:
    from numo9.ledger.models import JournalEntry, JournalStatus

    with org_context(organisation):
        return (
            JournalEntry.objects.filter(
                source_type=SOURCE_TYPE,
                source_id=source_id(date_from, date_to),
                status__in=(
                    JournalStatus.DRAFT,
                    JournalStatus.AWAITING_APPROVAL,
                    JournalStatus.POSTED,
                ),
            )
            .order_by("-pk")
            .first()
        )


def penalty_suggestion(organisation: Any, date_from: dt.date, date_to: dt.date) -> Suggestion:
    from numo9.finance.supplier_interest import non_deductible_interest

    found = non_deductible_interest(organisation, date_from, date_to)
    account, offset = _accounts(organisation)
    suggestion = Suggestion(
        date_from,
        date_to,
        found.total,
        list(found.rows),
        account=account,
        offset=offset,
        existing=_existing(organisation, date_from, date_to),
    )
    if found.total > 0 and account is not None and offset is not None:
        amount = f"{found.total:.2f}"
        suggestion.lines = [
            {"account": offset.code, "debit": amount, "credit": "0.00", "book": "tax"},
            {"account": account.code, "debit": "0.00", "credit": amount, "book": "tax",
             "tax_category": CATEGORY},
        ]  # fmt: skip
    return suggestion


def create_penalty_draft(
    organisation: Any, date_from: dt.date, date_to: dt.date, *, user: Any = None
) -> tuple[Any, bool]:
    """The draft tax-adjustment journal of the period (module docstring)."""
    from django.db import transaction

    from numo9.audit import service as audit
    from numo9.ledger.models import Book, JournalCategory, JournalType
    from numo9.ledger.services import save_draft
    from numo9.ledger.validation import JournalSpec, LineSpec

    with transaction.atomic():
        suggestion = penalty_suggestion(organisation, date_from, date_to)
        if suggestion.existing is not None:
            return suggestion.existing, False
        if suggestion.amount <= 0 or suggestion.account is None:
            raise SuggestionRefused(
                _("There is no not-deductible penalty interest from %(start)s to %(end)s.")
                % {"start": date_from.isoformat(), "end": date_to.isoformat()},
                "finance.tax_adjustment.nothing",
            )
        if suggestion.offset is None:
            raise SuggestionRefused(
                _("The chart has no retained earnings account for the tax adjustment."),
                "finance.tax_adjustment.no_retained_earnings",
            )
        amount = suggestion.amount
        spec = JournalSpec(
            date=date_to,
            type=JournalType.ADJUSTMENT,
            journal_type=JournalCategory.TAX_ADJUSTMENT,
            narration=_(
                "Not-deductible penalty interest %(start)s to %(end)s (Schedule 1 line 128)"
            )
            % {"start": date_from.isoformat(), "end": date_to.isoformat()},
            source_type=SOURCE_TYPE,
            source_id=suggestion.source_id,
            lines=(
                LineSpec(suggestion.offset, debit=amount, book=Book.TAX),
                LineSpec(
                    suggestion.account,
                    credit=amount,
                    book=Book.TAX,
                    tax_category=CATEGORY,
                    description=_("Fines and penalties — not deductible"),
                ),
            ),
        )
        entry = save_draft(spec, organisation=organisation, user=user)
        with org_context(organisation):
            audit.record(
                "finance.tax_adjustment.drafted",
                obj=entry,
                meta={
                    "kind": "penalty_interest",
                    "date_from": date_from.isoformat(),
                    "date_to": date_to.isoformat(),
                    "amount": f"{amount:.2f}",
                },
                actor=user if getattr(user, "is_authenticated", False) else None,
            )
    return entry, True


__all__ = [
    "SOURCE_TYPE",
    "Suggestion",
    "SuggestionRefused",
    "create_penalty_draft",
    "penalty_suggestion",
]
