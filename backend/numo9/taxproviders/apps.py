from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class TaxProvidersConfig(AppConfig):
    """Tax-payment providers (P-06, ADR-0017): the ``TaxPaymentProvider`` interface G-09 pays
    through (``numo9.taxproviders.interface`` — the only module ``numo9.taxpayments`` imports),
    the adapters (``numo9.taxproviders.adapters``: sandbox stub, bank bill-payment file,
    production skeleton), the per-organisation route, the provider call log, the status poller
    and the provider webhook endpoint."""

    name = "numo9.taxproviders"
    label = "taxproviders"
    verbose_name = _("Tax-payment providers")

    def ready(self) -> None:
        from .adapters.stub import StubTaxPaymentProvider
        from .registry import registry

        # The sandbox adapter (P-06-T07): every organisation may choose it (no money moves).
        registry.register(StubTaxPaymentProvider, sandbox=True)
