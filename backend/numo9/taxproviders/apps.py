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
        from .adapters.http import StubHttpProvider
        from .adapters.stub import StubTaxPaymentProvider
        from .registry import registry

        # The sandbox adapters: in-process (P-06-T07) and over HTTP (the provider-stub service,
        # P-06-T09 / T10). Every organisation may choose them (no money moves).
        registry.register(StubTaxPaymentProvider, sandbox=True)
        registry.register(StubHttpProvider, sandbox=True)

        # The bank-file route (P-06-T11): a CPA 005 or CSV bill-payment file.
        from .adapters.bank_file import BankBillPaymentFileProvider

        registry.register(BankBillPaymentFileProvider, route="bank_file")

        # The production provider (P-06-T12): a skeleton behind the platform flag until the
        # Client chooses the provider (ADR-0017).
        from .adapters.production import ProductionTaxPaymentProvider
        from .registry import PRODUCTION_FLAG

        registry.register(ProductionTaxPaymentProvider, flag=PRODUCTION_FLAG)
