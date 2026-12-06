from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PaymentsConfig(AppConfig):
    """Online payments (P-01…P-05, Phase 4): organisations and practices accept their own
    customers' payments through Stripe Connect (ADR-0017). P-01-T03 adds the gateway account
    (``PaymentGatewayAccount``, one active per owner)."""

    name = "numo9.payments"
    label = "payments"
    verbose_name = _("Online payments")
