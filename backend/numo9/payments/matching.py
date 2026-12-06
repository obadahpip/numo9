"""Stripe payouts in bank reconciliation (P-01-T10, [EXTRA] E8).

A payout's journal (``payments.payout``, P-01-T09) puts one line on the payouts bank account: the
amount that reaches the bank. When the bank statement is imported (F-02), the deposit of the same
amount is suggested for it (F-05 suggestions): amounts equal to the cent, and — registered here —
a **payout bonus** of 20 points for a payout dated up to 3 days from the statement line (Stripe's
arrival date vs the bank's posting date), offered even when the account's own window is shorter.
The candidate shows as kind ``stripe_payout`` and carries the payout id and "Stripe" as reference
texts, so a statement line described "STRIPE PAYOUT po_…" also scores the reference points.
Nothing is matched until a person says OK; a payout matched once is never suggested again (F-05:
a matched ledger line is not offered).
"""

from __future__ import annotations

from collections.abc import Sequence

from numo9.banking.reconciliation.ledger import SOURCE_KINDS, SOURCE_TEXTS
from numo9.banking.reconciliation.suggestions import SOURCE_BONUSES

PAYOUT_SOURCE = "payments.payout"
PAYOUT_BONUS = 20
PAYOUT_DAYS = 3


def payout_texts(ids: Sequence[str]) -> dict[str, list[str]]:
    from .models import StripePayout

    rows = StripePayout.objects.filter(public_id__in=ids).values_list("public_id", "payout_id")
    return {str(pk): [payout, "Stripe"] for pk, payout in rows}


def register() -> None:
    SOURCE_KINDS[PAYOUT_SOURCE] = "stripe_payout"
    SOURCE_TEXTS[PAYOUT_SOURCE] = payout_texts
    SOURCE_BONUSES[PAYOUT_SOURCE] = ("payout", PAYOUT_BONUS, PAYOUT_DAYS)
