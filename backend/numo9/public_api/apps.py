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
        from . import schema_ext  # noqa: F401  (OpenAPI security scheme of both credentials)
