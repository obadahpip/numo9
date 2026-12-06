"""The assisted route (G-09-T19) — always available, with or without a provider.

``assisted_payload(obligation, language="en")`` — what the assisted panel shows with copy
buttons: the agency, the deep link to its online payment page (``data/assisted_links.json``,
opened in a new tab), the Business Number (the first 9 digits of a CRA program account; the
10-digit file number for Revenu Québec), the program account, the period end, the amount (the
balance) and the remittance reference.

``record_payment(obligation, user, *, paid_on, confirmation_no, source_account, amount=None,
confirm_duplicate=False)`` — "I've paid — record it": the person (``tax.payments.initiate``)
records a payment made on the agency's site with its date (not in the future), confirmation
number and the bank account it left from. It becomes an **assisted** tax payment that is
**confirmed** at once and posts the **same journal** as a provider payment (G-09-T17 hook) —
for payroll through N-07's ``mark_paid``. Refused:

- a payment already in flight for the obligation (``taxpayments.record.in_flight``) — cancel it
  first, never pay twice;
- **duplicate detection**: a confirmed payment of the same obligation and amount dated within 7
  days of ``paid_on`` (``taxpayments.record.duplicate``, "Did you already record this payment?")
  unless the person confirms it is another one (``confirm_duplicate``);
- the amount checks of ``start_payment`` (nothing owing, over the balance).
"""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

from django.utils.translation import gettext as _

from numo9.documents.formatting import format_money
from numo9.taxproviders.interface import remittance_reference
from numo9.tenancy.context import org_context

from .approvals import _require
from .models import (
    EventSource,
    PaymentRoute,
    PaymentStatus,
    TaxObligation,
    TaxPayment,
    TaxPaymentError,
)
from .payments import in_flight, start_payment
from .permissions import PAYMENTS_INITIATE
from .status_updates import confirm

LINKS = Path(__file__).with_name("data") / "assisted_links.json"
DUPLICATE_WINDOW = dt.timedelta(days=7)


@cache
def links() -> dict[str, dict[str, str]]:
    data: dict[str, dict[str, str]] = json.loads(LINKS.read_text(encoding="utf-8"))["links"]
    return data


def assisted_payload(obligation: TaxObligation, language: str = "en") -> dict[str, Any]:
    account = obligation.program_account or ""
    lang = "fr" if language.lower().startswith("fr") else "en"
    root = account[:10] if obligation.agency == "rq" else account[:9]
    return {
        "agency": obligation.agency,
        "agency_label": str(obligation.get_agency_display()),
        "link": links()[obligation.agency][lang],
        "business_number": root,
        "program_account": account,
        "period_end": obligation.period_end.isoformat() if obligation.period_end else None,
        "amount": f"{Decimal(obligation.balance):.2f}",
        "reference": remittance_reference(account, obligation.period_end) if account else "",
    }


def record_payment(
    obligation: TaxObligation,
    user: Any,
    *,
    paid_on: dt.date,
    confirmation_no: str,
    source_account: Any,
    amount: Decimal | None = None,
    confirm_duplicate: bool = False,
) -> TaxPayment:
    """Record a payment made on the agency's site (module docstring)."""
    from numo9.contacts.models import organisation_today

    organisation = obligation.organisation
    _require(
        user,
        organisation,
        PAYMENTS_INITIATE.key,
        "taxpayments.payment.permission",
        _("You can't pay taxes in this organisation."),
    )
    number = " ".join((confirmation_no or "").split())
    if not number:
        raise TaxPaymentError.on(
            "confirmation_no",
            _("Enter the confirmation number the agency gave you."),
            "taxpayments.record.confirmation",
        )
    if paid_on > organisation_today(organisation):
        raise TaxPaymentError.on(
            "paid_on",
            _("Record a payment once it is made: %(date)s is in the future.")
            % {"date": paid_on.isoformat()},
            "taxpayments.record.future",
        )
    if source_account is None:
        raise TaxPaymentError.on(
            "source_account",
            _("Choose the bank account the payment left from."),
            "taxpayments.record.source_account",
        )
    with org_context(organisation):
        if in_flight(obligation) is not None:
            raise TaxPaymentError.on(
                "obligation",
                _(
                    "A payment of this obligation is already in progress: cancel it before "
                    "recording one made elsewhere."
                ),
                "taxpayments.record.in_flight",
            )
        value = Decimal(obligation.balance if amount is None else amount).quantize(Decimal("0.01"))
        twin = TaxPayment.objects.filter(
            obligation=obligation,
            status=PaymentStatus.CONFIRMED,
            amount=value,
            payment_date__gte=paid_on - DUPLICATE_WINDOW,
            payment_date__lte=paid_on + DUPLICATE_WINDOW,
        ).first()
        if twin is not None and not confirm_duplicate:
            raise TaxPaymentError.on(
                "obligation",
                _(
                    "Did you already record this payment? %(amount)s was paid on %(date)s "
                    "(confirmation %(confirmation)s). Confirm if this is another payment."
                )
                % {
                    "amount": format_money(value),
                    "date": twin.payment_date.isoformat() if twin.payment_date else "",
                    "confirmation": twin.confirmation_no,
                },
                "taxpayments.record.duplicate",
            )
    started = start_payment(
        obligation,
        amount=value,
        user=user,
        route=PaymentRoute.ASSISTED,
        source_account=source_account,
        payment_date=paid_on,
    )
    return confirm(
        started.payment,
        number,
        source=EventSource.PERSON,
        actor=user,
        payment_date=paid_on,
    )
