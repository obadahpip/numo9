"""A loan's balance (FN-01-T08, used by the list and detail screens).

``outstanding(loan)`` — what is still owed (borrowed) or owed to the organisation (lent), as a
positive amount: the posted balance of the loan's own account (credit − debit for a liability,
debit − credit for a receivable), plus an existing loan's opening balance while it still waits in
a **draft** conversion (the conversion's opening journal posts it when finalised). A loan without
an account owes nothing yet. FN-03's payment postings reduce it through the same ledger account,
so the GL and the loan always agree.
"""

from __future__ import annotations

from decimal import Decimal

from numo9.tenancy.context import org_context

from .models import Loan, OpeningSource

ZERO = Decimal("0.00")


def posted_balance(loan: Loan) -> Decimal:
    from numo9.ledger.balances import balances

    if loan.loan_account_id is None:
        return ZERO
    with org_context(loan.organisation):
        net = balances(
            "accounting", accounts=[loan.loan_account_id], organisation=loan.organisation
        ).get(loan.loan_account_id, ZERO)
    return -net if loan.is_borrowed else net


def pending_conversion(loan: Loan) -> Decimal:
    """The opening balance waiting in a draft conversion (zero once finalised or otherwise)."""
    if loan.opening_source != OpeningSource.CONVERSION or loan.opening_balance is None:
        return ZERO
    from numo9.conversion.services import current_session

    session = current_session(loan.organisation)
    if session is None or session.is_finalised:
        return ZERO
    return loan.opening_balance


def outstanding(loan: Loan) -> Decimal:
    return posted_balance(loan) + pending_conversion(loan)
