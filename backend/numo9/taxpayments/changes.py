"""Change after scheduling (G-09-T21) — a late adjustment or a recalculation moves the amount
owing after a payment was scheduled.

``amount_changed(obligation, old_amount)`` — called by the obligation builders
(``obligations.upsert``) whenever a rebuild changes ``amount_due``: every **scheduled** payment
of the obligation goes to **needs review** (with the old and new amounts in its event) and the
people are notified (``tax.payment_needs_review``). Such a payment is **not** sent on its date
(the scheduler only sends *scheduled* payments); a person checks it, then sends or cancels it.
"""

from __future__ import annotations

from decimal import Decimal

from django.utils.translation import gettext as _

from numo9.documents.formatting import format_money

from . import notices
from .models import EventSource, PaymentStatus, TaxObligation, TaxPayment
from .states import transition


def amount_changed(obligation: TaxObligation, old_amount: Decimal) -> list[TaxPayment]:
    flagged: list[TaxPayment] = []
    scheduled = TaxPayment.objects.filter(
        obligation=obligation, status=PaymentStatus.SCHEDULED, deleted_at__isnull=True
    )
    for payment in scheduled:
        flagged.append(
            transition(
                payment,
                PaymentStatus.NEEDS_REVIEW,
                source=EventSource.SYSTEM,
                note=str(_("The amount owing changed after the payment was scheduled")),
                data={
                    "old_amount": f"{Decimal(old_amount):.2f}",
                    "new_amount": f"{Decimal(obligation.amount_due):.2f}",
                },
            )
        )
    if flagged:
        notices.send(
            notices.REVIEW_EVENT,
            obligation,
            old=format_money(Decimal(old_amount)),
            new=format_money(Decimal(obligation.amount_due)),
        )
    return flagged
