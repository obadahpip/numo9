from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PaymentsConfig(AppConfig):
    """Online payments (P-01…P-05, Phase 4): organisations and practices accept their own
    customers' payments through Stripe Connect (ADR-0020). P-01-T03 adds the gateway account
    (``PaymentGatewayAccount``, one active per owner)."""

    name = "numo9.payments"
    label = "payments"
    verbose_name = _("Online payments")

    def ready(self) -> None:
        from . import (
            config,  # noqa: F401  (system checks payments.E001 / E002, P-01-T05)
            dispute_alerts,  # disputes needing a response: alert + dashboard tile (P-05-T09)
            disputes,  # noqa: F401  (card disputes, P-05-T05)
            fulfilment,  # noqa: F401  (Checkout events of practice accounts, P-03-T04)
            fx,  # foreign-currency payments (P-02-T09)
            handlers,  # noqa: F401  (account / capability events, P-01-T07)
            invoice_payments,  # payment intent events (P-02-T07)
            mandate_events,  # noqa: F401  (setup intent / mandate / payment method events, P-04-T05)
            pad,  # PAD failures (P-02-T08)
            payouts,  # noqa: F401  (payout events, P-01-T09)
            receipts,  # receipts (P-02-T10)
            refund_events,  # noqa: F401  (refunds made in Numo9 or in Stripe, P-05-T04)
            service_bills,  # the organisation's bill of a service purchase (P-03-T05)
            service_engagements,  # the engagement a service purchase starts (P-03-T06)
        )
        from .matching import register

        register()  # Stripe payouts in bank-reconciliation suggestions (P-01-T10)
        invoice_payments.register()  # failed counter + pending payments seams (P-02-T07)
        fx.register()  # USD invoices: cross-currency payment, payout clearing amounts (P-02-T09)
        receipts.register()  # receipt PDF + email on success (P-02-T10)
        dispute_alerts.register()  # the dashboard tile "Disputes needing a response" (P-05-T09)
        pad.register()  # PAD failure → reverse, notify organisation and payer (P-02-T08)
        service_bills.register()  # service purchase → the organisation's paid bill (P-03-T05)
        service_engagements.register()  # service purchase → engaged engagement (P-03-T06)
        from .chain import register as register_chain

        register_chain()  # chain pay link on invoice approval (D-08-T02)
        from .statement_links import register as register_statement

        register_statement()  # the statement email's pay link (D-08-T07)
        from .autocollect import register as register_autocollect

        register_autocollect()  # automatic collection on approval (P-04-T07)
        from .failures import register as register_failures

        register_failures()  # retries and failure notices of automatic collections (P-04-T08)

        from numo9.tenancy.sweep import SWEEP_FACTORIES

        # Tenant sweep of the invoice pay-link routes (P-02-T15).
        SWEEP_FACTORIES["payments.InvoicePayLink"] = _sweep_pay_link
        # The organisation-level settings views (D-08-T06, P-04-T06) share the default row.
        SWEEP_FACTORIES["payments.PaymentPreference"] = _sweep_preference


def _sweep_pay_link(organisation: Any) -> Any:
    from numo9.sales.apps import _sweep_invoice

    from .paylinks import issue_link

    link, _token = issue_link(_sweep_invoice(organisation))
    return link


def _sweep_preference(organisation: Any) -> Any:
    from .models import PaymentPreference

    row, _created = PaymentPreference._base_manager.get_or_create(
        organisation=organisation, contact=None, invoice=None, recurring_template=None
    )
    return row
