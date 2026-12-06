"""The production provider adapter — **skeleton** (P-06-T12, ADR-0017).

ADR-0017 leaves the production route to the Client: no CRA-listed payment service provider is
contracted yet (phase plan §1.5, "ADR-003"). This adapter is the place the chosen provider's
integration goes, **behind the platform feature flag** ``taxpayments.production_provider``
(``registry.PRODUCTION_FLAG``: the registry refuses it for an organisation without the flag) and
the settings ``NUMO9_TAXPAY_PROVIDER_URL`` / ``_TOKEN`` / ``_CLIENT_CERT`` / ``_CLIENT_KEY``
(credentials platform-level, never per organisation).

Until then every call raises ``ProviderUnavailable`` ``taxproviders.not_configured`` (G-09 then
offers the bank-file and assisted routes), ``health()`` answers configured = False, and the
contract suite (P-06-T16) reports it **"not executed — no provider"**. When the provider is
chosen:

1. fill in ``_quote_body`` / ``_initiate_body`` / ``_payment`` / ``_status`` with its API (the
   HTTP client base — timeouts, retries only for idempotent calls, mTLS, request signing — is
   ready, ``adapters.http``);
2. add its status words to ``data/status_map.json`` under ``production``;
3. set ``NUMO9_TAXPAY_PROVIDER_SANDBOX_URL`` and run ``pytest tests/test_taxproviders_contract.py``
   against its sandbox; record the result and the decision in ADR-0017;
4. turn the flag on for pilot organisations.

Nothing here claims a live integration: no request is ever sent while the URL is empty.
"""

from __future__ import annotations

from typing import Any, ClassVar

from django.conf import settings
from django.utils import timezone

from ..interface import (
    CancelResult,
    Health,
    ObligationRef,
    PaymentRequest,
    ProviderPayment,
    ProviderStatus,
    ProviderUnavailable,
    Quote,
    TaxPaymentProvider,
    normalise,
)
from .http import HttpProviderClient

NOT_CONFIGURED = "taxproviders.not_configured"


def provider_settings() -> dict[str, str]:
    """URL and credentials: the encrypted ProviderAccount (P-06-T18) when there is one, else the
    environment settings."""
    from ..secrets import base_url, credentials

    stored = credentials("production")
    return {
        "url": base_url("production", "NUMO9_TAXPAY_PROVIDER_URL"),
        "token": str(stored.get("token") or getattr(settings, "NUMO9_TAXPAY_PROVIDER_TOKEN", "")),
        "client_cert": getattr(settings, "NUMO9_TAXPAY_PROVIDER_CLIENT_CERT", ""),
        "client_key": getattr(settings, "NUMO9_TAXPAY_PROVIDER_CLIENT_KEY", ""),
    }


class ProductionTaxPaymentProvider(TaxPaymentProvider):
    """The Client's chosen provider (module docstring) — not chosen yet."""

    key: ClassVar[str] = "production"
    label: ClassVar[str] = "Payment provider (production — pending the Client's choice)"
    supports_cancel_after_submit: ClassVar[bool] = False
    supports_webhooks: ClassVar[bool] = False

    def __init__(self, client: HttpProviderClient | None = None) -> None:
        self._client = client

    @property
    def client(self) -> HttpProviderClient:
        if self._client is not None:
            return self._client
        values = provider_settings()
        if not values["url"]:
            raise ProviderUnavailable(
                "no production tax-payment provider is configured (ADR-0017: pending the "
                "Client's choice)",
                code=NOT_CONFIGURED,
            )
        cert = (values["client_cert"], values["client_key"]) if values["client_cert"] else None
        self._client = HttpProviderClient(
            self.key, values["url"], token=values["token"], client_cert=cert
        )
        return self._client

    # ---- the provider's API (placeholders until the Client chooses) ------------------------

    def _not_mapped(self) -> ProviderUnavailable:
        return ProviderUnavailable(
            "the production provider's API is not mapped yet (ADR-0017)", code=NOT_CONFIGURED
        )

    def quote(self, obligation: ObligationRef) -> Quote:
        _client = self.client
        raise self._not_mapped()

    def initiate(self, request: PaymentRequest, idempotency_key: str) -> ProviderPayment:
        _client = self.client
        raise self._not_mapped()

    def status(self, ref: str) -> ProviderStatus:
        _client = self.client
        raise self._not_mapped()

    def cancel(self, ref: str) -> CancelResult:
        _client = self.client
        raise self._not_mapped()

    def _status(self, ref: str, body: dict[str, Any]) -> ProviderStatus:
        """How a mapped answer becomes a ``ProviderStatus`` (for the future mapping)."""
        raw = str(body.get("status", ""))
        return ProviderStatus(
            ref,
            normalise(self.key, raw),
            raw,
            str(body.get("confirmation_number") or ""),
            str(body.get("failure_reason") or ""),
            timezone.now(),
        )

    def health(self) -> Health:
        if not provider_settings()["url"]:
            return Health(
                self.key,
                ok=False,
                configured=False,
                message="Not configured — the production provider is pending the Client's "
                "choice (ADR-0017).",
            )
        return Health(
            self.key,
            ok=False,
            configured=True,
            message="Configured, but the provider's API is not mapped yet (ADR-0017).",
        )
