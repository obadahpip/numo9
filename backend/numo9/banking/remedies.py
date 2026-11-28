"""Remedy suggestions for a negative balance (F-07-T06).

When a posting would take a bank or cash account below zero (F-07-T03's ``Projection``), the
inline panel (F-07-T07) offers what was most likely missing — **for the shortfall** (the amount
that brings the lowest balance back to zero, ``−lowest``), dated the posting's date (the day the
money must be there by: every later day is covered too):

1. **A transfer from a funded account** (``kind: "transfer"``) — another active bank account of
   the organisation (chequing, savings or cash; same currency) that the transfer itself doesn't
   take below zero (the F-07-T02 projector, from that date on); the best funded first. Only for
   an account with a bank profile (a transfer needs one on each side). "Fund Petty Cash from TD
   Chequing".
2. **A Shareholder-loan entry** (``kind: "shareholder_loan"``) — the owner paid personally:
   Dr the account / Cr Shareholder Loan (the account coded ``2900``, else the first liability
   named "Shareholder loan" or "Due to shareholder"). The teardown: *Dr 1000 Petty Cash
   994.17 / Cr 2900 Shareholder Loan 994.17*.

``suggest(projection)`` returns them in that order as plain dicts (the API's ``remedies`` on each
shortfall, ``numo9.ledger.policy.shortfall_payload``): at most one transfer (the best funded
account), then the loan entry when the chart has the account. The Exceptions engine's NEG_CASH
fix (K-09-T06) finds the shareholder loan the same way (``shareholder_loan_account``).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db.models import Q
from django.utils.translation import gettext as _

from numo9.ledger.models import Account, AccountType
from numo9.tenancy.context import org_context

from .models import BankAccount, BankAccountType

T = BankAccountType

#: The account types a transfer remedy may take the money from (liabilities never: borrowing on
#: a card to fund petty cash isn't a fix; clearing accounts hold money in transit).
FUNDING_TYPES = (T.CHEQUING, T.SAVINGS, T.CASH)
#: The chart code of the Shareholder Loan account (C-01's Canadian template; K-09's default).
SHAREHOLDER_LOAN_CODE = "2900"


def shareholder_loan_account(code: str = SHAREHOLDER_LOAN_CODE) -> Account | None:
    """The account coded ``code``, else the first liability named "Shareholder loan" or "Due to
    shareholder" (the Canadian template's 2600) — in the active organisation."""
    found: Account | None = Account.objects.filter(code=code).first() if code else None
    if found is None:
        found = (
            Account.objects.filter(type=AccountType.LIABILITY)
            .filter(
                Q(name_i18n__icontains="shareholder loan")
                | Q(name_i18n__icontains="shareholder's loan")
                | Q(name_i18n__icontains="due to shareholder")
            )
            .order_by("code")
            .first()
        )
    return found


def funded_accounts(
    bank: BankAccount, amount: Decimal, date: dt.date, today: dt.date
) -> list[tuple[Decimal, BankAccount]]:
    """The other active accounts that can send ``amount`` on ``date`` without going below zero
    (``(balance today, account)``, the best funded first)."""
    from .balances import ledger_balance
    from .projector import minimum_running_balance

    found: list[tuple[Decimal, BankAccount]] = []
    others = (
        BankAccount.objects.pickable()
        .select_related("gl_account")
        .filter(type__in=FUNDING_TYPES, currency__iexact=bank.currency)
        .exclude(pk=bank.pk)
        .order_by("display_name", "pk")
    )
    for other in others:
        after = minimum_running_balance(other.gl_account, date, -amount, today=today)
        if not after.goes_negative:
            found.append((ledger_balance(other, today), other))
    found.sort(key=lambda pair: -pair[0])
    return found


def _money(amount: Decimal) -> str:
    return f"{amount:.2f}"


def _line(
    account: Account, debit: Decimal = Decimal("0.00"), credit: Decimal = Decimal("0.00")
) -> dict[str, Any]:
    return {
        "account": {"id": str(account.public_id), "code": account.code, "name": account.name},
        "debit": _money(debit),
        "credit": _money(credit),
    }


def suggest(projection: Any, *, today: dt.date | None = None) -> list[dict[str, Any]]:
    """The remedies for one shortfall (module docstring); ``[]`` when it doesn't go negative."""
    from numo9.ledger.validation import format_amount

    shortfall = -projection.lowest
    if shortfall <= 0:
        return []
    account: Account = projection.account
    date: dt.date = projection.on
    today = today or projection.today
    remedies: list[dict[str, Any]] = []
    with org_context(account.organisation):
        bank = BankAccount.objects.filter(gl_account=account, deleted_at__isnull=True).first()
        if bank is not None:
            funded = funded_accounts(bank, shortfall, date, today)
            if funded:
                balance, source = funded[0]
                remedies.append(
                    {
                        "kind": "transfer",
                        "label": _("Fund %(account)s from %(from)s")
                        % {"account": bank.display_name, "from": source.display_name},
                        "amount": _money(shortfall),
                        "date": date.isoformat(),
                        "from_account": {
                            "id": str(source.public_id),
                            "name": source.display_name,
                            "balance": _money(balance),
                        },
                        "to_account": {"id": str(bank.public_id), "name": bank.display_name},
                    }
                )
        loan = shareholder_loan_account()
        if loan is not None:
            amount = format_amount(shortfall)
            remedies.append(
                {
                    "kind": "shareholder_loan",
                    "label": _("Record as owner paid (%(loan)s)") % {"loan": loan.name},
                    "amount": _money(shortfall),
                    "date": date.isoformat(),
                    "narration": _("Owner funded %(account)s") % {"account": account.name},
                    "entry": _("Dr %(account)s %(amount)s / Cr %(loan)s %(amount)s")
                    % {
                        "account": f"{account.code} {account.name}",
                        "loan": f"{loan.code} {loan.name}",
                        "amount": amount,
                    },
                    "lines": [_line(account, debit=shortfall), _line(loan, credit=shortfall)],
                }
            )
    return remedies
