"""Posting on confirmation (G-09-T17) — docs/specs/tax-payments-accounting-rules.md §3.

``post_payment(payment)`` (an ``status_updates.AFTER_CONFIRMED`` hook, so it runs once per
confirmation, whatever confirmed it — poller, webhook, bank file, record):

- **once** — a payment that has a journal is left alone (a replayed confirmation posts nothing);
- the bank account — the payment's source account, else the route's default (Settings ▸ Tax
  payment route); without one nothing is posted and the payment says why
  (``details["posting_error"]``) — the confirmation stands, money moved;
- the journal, through the **C-02 posting engine**, dated the **payment date**, book **both**,
  type *payment*, source ``taxpayments.payment`` + the payment's id, in the obligation's lock
  module, narration "Tax payment · <obligation> · <program account> · confirmation …":

  ===================  ==================================================  ==========
  kind                 Dr                                                   module
  ===================  ==================================================  ==========
  gst_hst              GST/HST payable (system role ``gst_hst_payable``)   Tax
  qst                  QST payable (``qst_payable``)                        Tax
  corp_* (2)           income tax payable (the G-08 tax profile's / chart)  GL
  prov_payroll         EHT payable (``eht_payable``)                        Payroll
  payroll_remittance   **N-07 ``remittances.payments.mark_paid``** posts its own journal (Dr the
                       payroll liabilities split by what is owed / Cr bank) — linked, never a
                       second journal; the remittance is marked paid (N-07 calendar)
  ===================  ==================================================  ==========

  Cr the bank account's ledger account (F-01).
- corporate payments are also recorded as G-08 ``InstalmentPayment`` rows with source
  ``tax_payments`` (G-08's "G-09 feed"; the computation is marked out of date);
- the obligation's ``amount_paid`` grows by the amount (row lock) — balance and status follow.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.taxproviders.interface import ProviderError, resolve_route
from numo9.tenancy.context import org_context

from .models import ObligationKind, TaxObligation, TaxPayment

SOURCE_TYPE = "taxpayments.payment"
ROLE_OF: dict[str, str] = {
    ObligationKind.GST_HST: "gst_hst_payable",
    ObligationKind.QST: "qst_payable",
    ObligationKind.PROV_PAYROLL: "eht_payable",
}
MODULE_OF: dict[str, str] = {
    ObligationKind.GST_HST: "tax",
    ObligationKind.QST: "tax",
    ObligationKind.PROV_PAYROLL: "payroll",
    ObligationKind.CORP_INSTALMENT: "gl",
    ObligationKind.CORP_BALANCE: "gl",
}


class PostingProblem(Exception):
    pass


def _bank(payment: TaxPayment) -> Any:
    from numo9.banking.models import BankAccount

    if payment.source_account_id:
        return BankAccount.objects.select_related("gl_account").get(pk=payment.source_account_id)
    try:
        route = resolve_route(payment.organisation)
    except ProviderError:  # an unavailable provider: no default from the route
        route = None
    account_id = route.source_account_id if route is not None else None
    if account_id is None:
        raise PostingProblem(
            _("Choose the bank account the payment left from: nothing was posted yet.")
        )
    return BankAccount.objects.select_related("gl_account").get(pk=account_id)


def _liability(payment: TaxPayment) -> Any:
    from numo9.ledger.models import Account

    kind = payment.obligation.kind
    if kind in ROLE_OF:
        account = Account.objects.filter(system_role=ROLE_OF[kind], deleted_at__isnull=True).first()
    else:
        from numo9.corptax.provision import default_accounts

        account = default_accounts(payment.organisation)[1]
    if account is None:
        raise PostingProblem(
            _("No liability account for %(kind)s in the chart: nothing was posted yet.")
            % {"kind": payment.obligation.get_kind_display()}
        )
    return account


def _narration(payment: TaxPayment) -> str:
    obligation = payment.obligation
    return _("Tax payment · %(obligation)s · %(account)s · confirmation %(confirmation)s") % {
        "obligation": obligation.label,
        "account": obligation.program_account or "—",
        "confirmation": payment.confirmation_no,
    }


def _day(payment: TaxPayment) -> dt.date:
    if payment.payment_date is None:  # confirm() always sets it
        raise PostingProblem(_("The payment has no payment date: nothing was posted yet."))
    return payment.payment_date


def _post_journal(payment: TaxPayment, bank: Any) -> Any:
    from numo9.ledger.models import Book, JournalType
    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec, LineSpec

    amount = Decimal(payment.amount)
    spec = JournalSpec(
        date=_day(payment),
        lines=(
            LineSpec(
                account=_liability(payment),
                debit=amount,
                book=Book.BOTH,
                description=payment.obligation.label,
            ),
            LineSpec(
                account=bank.gl_account,
                credit=amount,
                book=Book.BOTH,
                description=_("Paid to %(agency)s")
                % {"agency": payment.obligation.get_agency_display()},
            ),
        ),
        type=JournalType.PAYMENT,
        narration=_narration(payment),
        source_type=SOURCE_TYPE,
        source_id=str(payment.public_id),
    )
    return post_journal(
        spec,
        organisation=payment.organisation,
        user=None,
        module=MODULE_OF[payment.obligation.kind],
    )


def _post_remittance(payment: TaxPayment, bank: Any) -> Any:
    from numo9.remittances.models import Remittance
    from numo9.remittances.payments import mark_paid

    remittance = Remittance.objects.get(public_id=payment.obligation.source_ref)
    result = mark_paid(
        remittance,
        payment.confirmation_no,
        bank,
        amount=Decimal(payment.amount),
        paid_on=payment.payment_date,
        method="g09",
        idempotency_key=payment.idempotency_key,
    )
    return result.journal


def _feed_corporate(payment: TaxPayment) -> None:
    from numo9.corptax.models import InstalmentPayment, PaymentSource

    day = _day(payment)
    year = int((payment.obligation.details or {}).get("tax_year") or day.year)
    InstalmentPayment(
        organisation=payment.organisation,
        tax_year=year,
        paid_on=day,
        amount=Decimal(payment.amount),
        reference=f"{payment.confirmation_no} · {payment.obligation.label}"[:120],
        source=PaymentSource.TAX_PAYMENTS,
    ).save()


def post_payment(payment: TaxPayment) -> TaxPayment:
    """Post a confirmed payment once (module docstring)."""
    organisation = payment.organisation
    with org_context(organisation):
        current: TaxPayment = TaxPayment.objects.select_related("obligation").get(pk=payment.pk)
        if current.journal_id is not None or current.status != "confirmed":
            return current
        try:
            with transaction.atomic():
                bank = _bank(current)
                kind = current.obligation.kind
                # amount paid first: the source's own save (N-07 mark_paid) rebuilds the
                # obligation and must see this payment as paid through tax payments
                obligation = TaxObligation.objects.select_for_update().get(pk=current.obligation_id)
                obligation.amount_paid = Decimal(obligation.amount_paid) + Decimal(current.amount)
                obligation.save(update_fields=["amount_paid", "updated_at"])
                if kind == ObligationKind.PAYROLL_REMITTANCE:
                    entry = _post_remittance(current, bank)
                else:
                    entry = _post_journal(current, bank)
                if kind in (ObligationKind.CORP_INSTALMENT, ObligationKind.CORP_BALANCE):
                    _feed_corporate(current)
                current.journal = entry
                current.source_account = bank
                details = dict(current.details or {})
                details.pop("posting_error", None)
                current.details = details
                current.save(update_fields=["journal", "source_account", "details", "updated_at"])
        except PostingProblem as problem:
            details = dict(current.details or {})
            details["posting_error"] = str(problem)
            current.details = details
            current.save(update_fields=["details", "updated_at"])
        return current
