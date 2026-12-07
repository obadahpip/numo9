from typing import Any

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

        # The dashboard tile "Taxes due" (G-09-T32, K-05).
        from .widget import register as register_widget

        register_widget()

        # Tenant sweep (G-09-T27): an obligation and a payment for the API routes.
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        SWEEP_FACTORIES["taxpayments.TaxObligation"] = _sweep_obligation
        SWEEP_FACTORIES["taxpayments.TaxPayment"] = _sweep_payment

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

        # The confirmation notice (G-09-T33).
        from .notices import on_confirmed as notify_confirmed

        if notify_confirmed not in AFTER_CONFIRMED:
            AFTER_CONFIRMED.append(notify_confirmed)

        # The receipt, after posting so it shows the journal (G-09-T24).
        from .receipts import queue_receipt

        if queue_receipt not in AFTER_CONFIRMED:
            AFTER_CONFIRMED.append(queue_receipt)

        # Failure handling (G-09-T23): still owing, notified, the assisted route suggested.
        from .failures import on_failed
        from .states import AFTER_FAILED

        if on_failed not in AFTER_FAILED:
            AFTER_FAILED.append(on_failed)


def _sweep_obligation(organisation: Any) -> Any:
    """A GST/HST obligation of 1,234.56 (tenant sweep, G-09-T27)."""
    import datetime as dt
    from decimal import Decimal

    from numo9.tenancy.context import org_context

    from .models import TaxObligation

    with org_context(organisation):
        found = TaxObligation.objects.filter(natural_key="gst_hst:sweep").first()
        if found is not None:
            return found
        row = TaxObligation(
            organisation=organisation,
            kind="gst_hst",
            agency="cra",
            program_account="123456782RT0001",
            label="GST/HST — sweep",
            period_start=dt.date(2026, 7, 1),
            period_end=dt.date(2026, 9, 30),
            due_date=dt.date(2026, 10, 31),
            amount_due=Decimal("1234.56"),
            source_type="sweep",
            natural_key="gst_hst:sweep",
        )
        row.save()
        return row


def _sweep_payment(organisation: Any) -> Any:
    """A scheduled payment of the sweep obligation (tenant sweep, G-09-T27)."""
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .models import TaxPayment

    obligation = _sweep_obligation(organisation)
    with org_context(organisation):
        found = TaxPayment.objects.filter(obligation=obligation).first()
        if found is not None:
            return found
        row = TaxPayment(
            organisation=organisation,
            obligation=obligation,
            amount=obligation.balance,
            route="provider",
            status="scheduled",
            scheduled_for=dt.date(2026, 10, 30),
            idempotency_key=f"sweep:{obligation.public_id}",
        )
        row.save()
        return row
