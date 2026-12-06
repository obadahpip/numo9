"""The bank-file route (G-09-T18) — a tax payment through a bill-payment file (P-06-T11).

1. ``provider_route.send(payment)`` on an organisation whose route is the bank file builds the
   file (CPA 005 through the shared EFT service, or the bank's CSV): the payment stays
   **initiated** with the provider reference and the file (``details["artifact"]``).
2. ``download(payment, user)`` → (file name, bytes): the person downloads it to upload to online
   banking — the payment becomes **submitted** (P-06 rule "submitted on download").
3. ``confirm_bank_processed(payment, bank_reference, user)`` — "confirm when the bank processed
   it": **confirmed** with the bank's reference, then the **same posting** as the provider route
   (G-09-T17 hook: Dr the liability / Cr the bank).

Both steps go through ``numo9.taxproviders.interface`` (the provider changes its own status; the
change reaches the payment through the status listener, G-09-T16), so the timeline shows them.
Refused when the payment isn't on the bank-file route (``taxpayments.bank_file.route``) or the
bank reference is empty (``taxpayments.bank_file.confirmation``).
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from numo9.taxproviders.interface import ProviderError, bank_file_confirm, bank_file_download
from numo9.tenancy.context import org_context

from .models import PaymentRoute, TaxPayment, TaxPaymentError


def _check(payment: TaxPayment) -> None:
    if payment.route != PaymentRoute.BANK_FILE or not payment.provider_ref:
        raise TaxPaymentError.on(
            "route",
            _("This payment isn't on the bank-file route."),
            "taxpayments.bank_file.route",
        )


def _reload(payment: TaxPayment) -> TaxPayment:
    with org_context(payment.organisation):
        payment.refresh_from_db()
    return payment


def download(payment: TaxPayment, user: Any = None) -> tuple[str, bytes]:
    _check(payment)
    try:
        return bank_file_download(payment.organisation, payment.provider_ref, user)
    except ProviderError as error:
        raise TaxPaymentError.on("file", str(error), error.code) from error


def confirm_bank_processed(
    payment: TaxPayment, bank_reference: str, user: Any = None
) -> TaxPayment:
    _check(payment)
    if not " ".join((bank_reference or "").split()):
        raise TaxPaymentError.on(
            "confirmation_no",
            _("Enter the bank's reference for the payment."),
            "taxpayments.bank_file.confirmation",
        )
    try:
        bank_file_confirm(payment.organisation, payment.provider_ref, bank_reference)
    except ProviderError as error:
        raise TaxPaymentError.on("confirmation_no", str(error), error.code) from error
    return _reload(payment)
