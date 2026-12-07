"""The F-01 bank account of an imported bank-type ledger account (T-01-T37, T41).

``bank_for(account)`` — the account's ``BankAccount`` profile, attached when missing
(``banking.services.attach_bank_account``) with the F-01 type its name and place say: an asset
bank account is *chequing*, *savings* ("savings", "high interest", "GIC") or *cash* ("petty
cash", "cash on hand", "float"); a liability bank account is a *credit card* ("visa",
"mastercard", "amex", "card"), a *line of credit* ("line of credit", "LOC") or a *loan*.
``None`` for an account that isn't a bank account.
"""

from __future__ import annotations

import re
from typing import Any

from numo9.banking.models import BankAccount, BankAccountType
from numo9.banking.services import attach_bank_account
from numo9.ledger.models import Account, AccountType

_SAVINGS = re.compile(r"\b(savings?|high interest|gic|term deposit)\b", re.IGNORECASE)
_CASH = re.compile(r"\b(petty cash|cash on hand|cash float|float|till)\b", re.IGNORECASE)
_CARD = re.compile(
    r"\b(visa|master\s*card|amex|american express|credit card|card)\b", re.IGNORECASE
)
_LOC = re.compile(r"\b(line of credit|loc|heloc)\b", re.IGNORECASE)


def type_for(account: Account) -> str:
    name = account.name
    if account.type == AccountType.LIABILITY:
        if _LOC.search(name):
            return BankAccountType.LINE_OF_CREDIT
        if _CARD.search(name):
            return BankAccountType.CREDIT_CARD
        return BankAccountType.LOAN if "loan" in name.casefold() else BankAccountType.CREDIT_CARD
    if _CASH.search(name):
        return BankAccountType.CASH
    if _SAVINGS.search(name):
        return BankAccountType.SAVINGS
    return BankAccountType.CHEQUING


def bank_for(
    account: Account | None, *, user: Any = None, currency: str = "CAD"
) -> BankAccount | None:
    if account is None or not account.is_bank:
        return None
    found: BankAccount | None = BankAccount._base_manager.filter(gl_account=account).first()
    if found is not None:
        return found
    name = account.name or account.code
    if BankAccount.objects.filter(display_name__iexact=name, deleted_at__isnull=True).exists():
        name = f"{name} ({account.code})"
    made: BankAccount = attach_bank_account(
        account, type=type_for(account), display_name=name, currency=currency, user=user
    )
    return made
