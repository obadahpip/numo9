"""Supplier hints (E-05-T12): learning from confirmed documents.

- ``learn(contact, account, tax_code)`` — called when a capture item is confirmed: the account and
  tax code the person kept (as proposed or corrected) become the supplier's hint. The same values
  as last time lengthen the ``streak``; different values start it again at 1.
- ``account_for(contact)`` / ``tax_key_for(contact)`` — what the next document of that supplier
  is prefilled with (``analysis``): the hint's account (confidence 0.85, High 0.95 from a streak
  of two), else the supplier's default purchase account (B-01, 0.80); the hint's tax code is the
  supplier default the G-02 resolver starts from (still checked against the printed amounts).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.utils import timezone

from .models import SupplierHint
from .providers.base import Candidate

if TYPE_CHECKING:
    from .analysis import Proposal

ONE = 0.85
SURE = 0.95
CONTACT_DEFAULT = 0.80


def hint_for(contact: Any) -> SupplierHint | None:
    if contact is None:
        return None
    found: SupplierHint | None = (
        SupplierHint.objects.select_related("account")
        .filter(contact=contact, deleted_at__isnull=True)
        .first()
    )
    return found


def learn(contact: Any, account: Any, tax_code: Any) -> SupplierHint | None:
    if contact is None or (account is None and tax_code is None):
        return None
    hint = hint_for(contact) or SupplierHint(organisation=contact.organisation, contact=contact)
    key = getattr(tax_code, "code", "") or ""
    same = (
        hint.pk is not None
        and hint.account_id == getattr(account, "pk", None)
        and (hint.tax_code_key == key)
    )
    hint.account = account
    hint.tax_code_key = key
    hint.streak = hint.streak + 1 if same else 1
    hint.confirmations += 1
    hint.last_confirmed_at = timezone.now()
    hint.save()
    return hint


def tax_key_for(contact: Any) -> str:
    hint = hint_for(contact)
    return hint.tax_code_key if hint is not None else ""


def apply(proposal: Proposal, contact: Any) -> Any:
    """Prefill the ``account`` field from the hint (or the supplier's default); returns the
    account used, for the tax mapping."""
    hint = hint_for(contact)
    account = None
    confidence = 0.0
    source = "hint"
    if hint is not None and hint.account is not None and hint.account.deleted_at is None:
        account = hint.account
        confidence = SURE if hint.streak >= 2 else ONE
    elif contact is not None and getattr(contact, "purchase_account", None) is not None:
        account = contact.purchase_account
        confidence, source = CONTACT_DEFAULT, "match"
    if account is None:
        return None
    proposal.fields["account"] = Candidate(
        "account", str(account.public_id), confidence, None, f"{account.code} · {account.name}"
    )
    proposal.extra.setdefault("sources", {})["account"] = source
    proposal.extra["hint"] = {
        "streak": hint.streak if hint else 0,
        "tax_code": hint.tax_code_key if hint else "",
    }
    return account
