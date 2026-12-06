from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PublicApiConfig(AppConfig):
    """Public API v1 and webhooks (W-01, ADR-0019): ``/api/public/v1/`` for integrations and
    Numo9's own apps — API keys and OAuth clients per organisation, scopes mapped to products,
    RFC 9457 problem+json errors, keyset pagination, idempotency keys, rate limits, signed
    webhooks from the transactional outbox and the full-ledger export.

    T03 the URL namespace, the base view and the problem+json error handler."""

    name = "numo9.public_api"
    label = "public_api"
    verbose_name = _("Public API")

    def ready(self) -> None:
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        from . import schema_ext  # noqa: F401  (OpenAPI security scheme of both credentials)
        from .health import install

        install()  # T24: endpoint health after every webhook delivery attempt

        # Public sweep (T08) of models no internal sweep needed a factory for.
        SWEEP_FACTORIES.setdefault("purchases.Bill", _sweep_bill)
        SWEEP_FACTORIES.setdefault("public_api.LedgerExport", _sweep_export)


def _sweep_bill(organisation: Any) -> Any:
    import datetime as dt

    from numo9.contacts.models import Contact
    from numo9.purchases.models import Bill
    from numo9.tenancy.context import org_context
    from numo9.tenancy.sweep import SWEEP_FACTORIES, make_row

    with org_context(organisation):
        factory = SWEEP_FACTORIES.get("contacts.Contact")
        supplier: Any = (
            factory(organisation) if factory is not None else make_row(Contact, organisation)
        )
        bill = Bill(organisation=organisation, contact=supplier, date=dt.date(2026, 6, 15))
        bill.save()
        return bill


def _sweep_export(organisation: Any) -> Any:
    import datetime as dt

    from .models import LedgerExport

    return LedgerExport._base_manager.create(
        organisation=organisation, book="accounting", date_to=dt.date(2026, 6, 30), format="csv"
    )
