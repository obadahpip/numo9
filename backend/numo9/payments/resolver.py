"""Pay link → invoice chain → current revision (P-02-T03).

``resolve(token, revision=None)`` → ``PayLinkState``:

- ``state`` — ``not_found`` (unknown token), ``revoked``, ``expired``, ``void`` (the invoice was
  voided: nothing owing), ``paid`` (no balance left on the current revision), ``draft`` (not posted
  — never payable), else ``payable``;
- ``invoice`` and its **current** revision (``revision``, number "101-1") with the balance due
  (``sales.current.open_balance`` — the current revision's total less payments and credits),
  the amount paid so far and the currency;
- ``superseded_from`` — the revision the link (or the URL's ``revision`` number) was for when it is
  no longer current: the page shows "This invoice was updated to 101-1 on <date>";
- ``redirect`` — True when the URL named a revision number that isn't current: the pay page
  answers 302 to the current page with the banner (a link sent for 101 always pays 101-1).

Runs in the link's organisation context (the payer isn't signed in).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.utils import timezone

from numo9.tenancy.context import org_context

from .models import InvoicePayLink
from .paylinks import find_link

ZERO = Decimal("0.00")


@dataclass
class PayLinkState:
    state: str
    link: InvoicePayLink | None = None
    invoice: Any = None
    revision: Any = None
    superseded_from: Any = None
    balance: Decimal = ZERO
    paid: Decimal = ZERO
    currency: str = "CAD"
    redirect: bool = False

    @property
    def payable(self) -> bool:
        return self.state == "payable"


def state_of(link: InvoicePayLink, revision_number: int | None = None) -> PayLinkState:
    from numo9.sales.current import open_balance
    from numo9.sales.models import InvoiceRevision, InvoiceStatus

    with org_context(link.organisation):
        invoice = (
            type(link.invoice)
            .objects.select_related("current_revision", "contact", "organisation")
            .get(pk=link.invoice_id)
        )
        current = invoice.current_revision
        named = None
        if revision_number is not None:
            named = InvoiceRevision.objects.filter(
                invoice=invoice, revision=revision_number
            ).first()
        issued_for = named or (link.revision if link.revision_id else None)
        superseded = issued_for if issued_for is not None and issued_for != current else None
        result = PayLinkState(
            state="payable",
            link=link,
            invoice=invoice,
            revision=current,
            superseded_from=superseded,
            currency=invoice.currency,
            redirect=named is not None and named != current,
        )
        if link.is_revoked:
            result.state = "revoked"
        elif link.is_expired(timezone.now()):
            result.state = "expired"
        elif invoice.status == InvoiceStatus.VOID:
            result.state = "void"
        elif current is None:
            result.state = "draft"
        else:
            result.balance = open_balance(invoice)
            total = Decimal(current.total)
            result.paid = max(ZERO, total - result.balance)
            if result.balance <= ZERO:
                result.state = "paid"
        return result


def resolve(token: str, revision: int | None = None) -> PayLinkState:
    link = find_link(token)
    if link is None:
        return PayLinkState(state="not_found")
    return state_of(link, revision)
