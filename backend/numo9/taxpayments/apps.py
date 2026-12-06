from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class TaxPaymentsConfig(AppConfig):
    """Tax payments (G-09, Tax): every tax amount owing by registration and period
    (``TaxObligation``, built from the G-03 / G-04 returns, the N-07 remittances and the G-08
    corporate tax computation) and its payments (``TaxPayment``) through the P-06 provider
    interface (``numo9.taxproviders.interface`` only — import-linter contract), with status
    tracking, posting and the downstream "paid" marks. Rules: docs/specs/
    tax-payments-accounting-rules.md."""

    name = "numo9.taxpayments"
    label = "taxpayments"
    verbose_name = _("Tax payments")

    def ready(self) -> None:
        # Obligations follow their sources (G-09-T07): returns, late adjustments, remittances,
        # corporate computations, instalments, provincial payroll taxes.
        from . import notices  # noqa: F401 - registers the notification events
        from .refresh import connect

        connect()

        # Audit viewer labels and ?scope=tax_payments (G-09-T26).
        from numo9.audit.presenter import ACTION_LABELS
        from numo9.audit.query import register_scope

        from .audit import ACTIONS, SCOPE_TYPES

        ACTION_LABELS.update(ACTIONS)
        register_scope("tax_payments", SCOPE_TYPES)

        # Provider status changes (poller, webhook) move the payments (G-09-T16).
        from numo9.taxproviders.interface import add_status_listener

        from .status_updates import on_provider_status

        add_status_listener(on_provider_status)

        # Posting on confirmation (G-09-T17).
        from .posting import post_payment
        from .status_updates import AFTER_CONFIRMED

        if post_payment not in AFTER_CONFIRMED:
            AFTER_CONFIRMED.append(post_payment)

        # Downstream "paid" marks and the W-01 event, after posting (G-09-T25).
        from .downstream import on_confirmed

        if on_confirmed not in AFTER_CONFIRMED:
            AFTER_CONFIRMED.append(on_confirmed)

        # The receipt, after posting so it shows the journal (G-09-T24).
        from .receipts import queue_receipt

        if queue_receipt not in AFTER_CONFIRMED:
            AFTER_CONFIRMED.append(queue_receipt)

        # Failure handling (G-09-T23): still owing, notified, the assisted route suggested.
        from .failures import on_failed
        from .states import AFTER_FAILED

        if on_failed not in AFTER_FAILED:
            AFTER_FAILED.append(on_failed)
