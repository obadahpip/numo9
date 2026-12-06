"""The HTTP client base of provider adapters (P-06-T10) — httpx with a 10 s timeout, tenacity
retries with exponential backoff **only for idempotent operations**, an mTLS option and a request
signing hook.

``HttpProviderClient(provider_key, base_url, *, timeout=settings.NUMO9_TAXPAY_HTTP_TIMEOUT, token=,
client_cert=(cert, key), verify=, signer=, max_attempts=3, backoff_initial=0.5, backoff_max=8,
transport=, sleep=)``:

- ``request(method, path, *, operation, json=None, idempotency_key="")`` → ``(status, body)``;
- **retries** — an operation in ``IDEMPOTENT`` (quote, status, health, cancel — asking twice
  changes nothing) is retried on a timeout, a connection error, a 429 or a 5xx, up to
  ``max_attempts`` with backoff; ``initiate`` is retried **only with an idempotency key** (sent
  as the ``Idempotency-Key`` header, so the provider returns the same payment); without a key it
  is sent once — a lost answer is then resolved by polling ``status``, never by a second
  initiate (P-06 business rule);
- **errors are typed** (``numo9.taxproviders.interface``): timeout → ``ProviderTimeout``;
  connection error, 429, 5xx → ``ProviderUnavailable`` (``http_status``); 401 / 403 →
  ``ProviderAuthError`` (configuration: not retried); 404 → ``UnknownReference``; 409 →
  ``IdempotencyConflict``; other 4xx → ``ProviderRefused``; a body that isn't a JSON object →
  ``ProviderError`` ``taxproviders.http.bad_response``;
- **mTLS** — ``client_cert=(certfile, keyfile)`` loads the client certificate into the TLS
  context (with ``verify`` as the CA bundle when it is a path);
- **signing** — ``signer(request)`` is called on every outgoing ``httpx.Request`` just before it
  is sent (a provider's HMAC header goes here); ``token`` adds ``Authorization: Bearer``.

``StubHttpProvider`` (key ``stub_http``, sandbox) is the adapter that talks to the
``provider-stub`` service (P-06-T09) through this client — the HTTP path of the interface,
exercised end to end in tests and in the dev stack.
"""

from __future__ import annotations

import ssl
import time
from collections.abc import Callable
from typing import Any, ClassVar

import httpx
from django.conf import settings
from django.utils import timezone
from tenacity import Retrying, retry_if_exception, stop_after_attempt, wait_exponential

from ..calls import request_hash
from ..interface import (
    CancelResult,
    Health,
    IdempotencyConflict,
    ObligationRef,
    PaymentRequest,
    ProviderError,
    ProviderPayment,
    ProviderRefused,
    ProviderStatus,
    ProviderTimeout,
    ProviderUnavailable,
    Quote,
    TaxPaymentProvider,
    UnknownReference,
    normalise,
)

IDEMPOTENT: frozenset[str] = frozenset({"quote", "status", "health", "cancel"})


class ProviderAuthError(ProviderUnavailable):
    """The provider refused the credentials (configuration): never retried."""

    retryable = False
    default_code = "taxproviders.http.auth"


def is_retryable(error: BaseException) -> bool:
    """A timeout, an outage, a 429 / 5xx — not an auth error, a refusal or a conflict."""
    return isinstance(error, ProviderError) and error.retryable


def should_retry(operation: str, idempotency_key: str) -> bool:
    return operation in IDEMPOTENT or (operation == "initiate" and bool(idempotency_key))


class HttpProviderClient:
    def __init__(
        self,
        provider_key: str,
        base_url: str,
        *,
        timeout: float | None = None,
        token: str = "",
        client_cert: tuple[str, str] | None = None,
        verify: bool | str = True,
        signer: Callable[[httpx.Request], None] | None = None,
        max_attempts: int = 3,
        backoff_initial: float = 0.5,
        backoff_max: float = 8.0,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self.provider_key = provider_key
        self.base_url = base_url.rstrip("/")
        self.timeout = float(
            timeout if timeout is not None else getattr(settings, "NUMO9_TAXPAY_HTTP_TIMEOUT", 10)
        )
        self.token = token
        self.signer = signer
        self.max_attempts = max(1, max_attempts)
        self.backoff_initial = backoff_initial
        self.backoff_max = backoff_max
        self.sleep = sleep
        self.transport = transport
        self.verify: bool | str | ssl.SSLContext = verify
        if client_cert is not None:
            context = ssl.create_default_context(cafile=verify if isinstance(verify, str) else None)
            context.load_cert_chain(*client_cert)
            self.verify = context

    def _client(self) -> httpx.Client:
        hooks: dict[str, list[Callable[..., Any]]] = {}
        if self.signer is not None:
            hooks["request"] = [self.signer]
        return httpx.Client(
            base_url=self.base_url,
            timeout=self.timeout,
            verify=self.verify,
            transport=self.transport,
            event_hooks=hooks,
        )

    def _once(
        self, method: str, path: str, json: Any, headers: dict[str, str]
    ) -> tuple[int, dict[str, Any]]:
        try:
            with self._client() as client:
                response = client.request(method, path, json=json, headers=headers)
        except httpx.TimeoutException as error:
            raise ProviderTimeout(
                f"{self.provider_key}: no answer within {self.timeout:g} s",
                path=path,
            ) from error
        except httpx.TransportError as error:
            raise ProviderUnavailable(
                f"{self.provider_key}: {type(error).__name__}",
                code="taxproviders.http.unreachable",
                path=path,
            ) from error
        code = response.status_code
        if code == 429 or code >= 500:
            raise ProviderUnavailable(
                f"{self.provider_key}: HTTP {code}",
                code="taxproviders.http.server",
                http_status=code,
            )
        if code in (401, 403):
            raise ProviderAuthError(f"{self.provider_key}: HTTP {code}", http_status=code)
        body = self._json(response)
        if code == 404:
            raise UnknownReference(str(body.get("message", "not found")), http_status=code)
        if code == 409:
            raise IdempotencyConflict(str(body.get("message", "conflict")), http_status=code)
        if code >= 400:
            raise ProviderRefused(
                str(body.get("message", f"HTTP {code}")),
                code="taxproviders.http.refused",
                http_status=code,
            )
        return code, body

    def _json(self, response: httpx.Response) -> dict[str, Any]:
        try:
            body = response.json()
        except ValueError as error:
            raise ProviderError(
                f"{self.provider_key}: the answer isn't JSON",
                code="taxproviders.http.bad_response",
                http_status=response.status_code,
            ) from error
        if not isinstance(body, dict):
            raise ProviderError(
                f"{self.provider_key}: the answer isn't a JSON object",
                code="taxproviders.http.bad_response",
                http_status=response.status_code,
            )
        return body

    def request(
        self,
        method: str,
        path: str,
        *,
        operation: str,
        json: Any = None,
        idempotency_key: str = "",
    ) -> tuple[int, dict[str, Any]]:
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        if not should_retry(operation, idempotency_key):
            return self._once(method, path, json, headers)
        retrying = Retrying(
            stop=stop_after_attempt(self.max_attempts),
            wait=wait_exponential(multiplier=self.backoff_initial, max=self.backoff_max),
            retry=retry_if_exception(is_retryable),
            reraise=True,
            sleep=self.sleep or time.sleep,
        )
        result: tuple[int, dict[str, Any]] = retrying(self._once, method, path, json, headers)
        return result


# ---- the sandbox over HTTP -----------------------------------------------------------------


def _organisation_id() -> str:
    from numo9.tenancy.context import current_org

    organisation = current_org()
    if organisation is None:
        raise ProviderUnavailable(
            "the sandbox provider runs in an organisation", code="taxproviders.stub.no_org"
        )
    return str(organisation.public_id)


class StubHttpProvider(TaxPaymentProvider):
    """The sandbox provider reached over HTTP (the ``provider-stub`` service)."""

    key: ClassVar[str] = "stub_http"
    label: ClassVar[str] = "Sandbox provider over HTTP (provider-stub)"
    supports_cancel_after_submit: ClassVar[bool] = True

    def __init__(self, client: HttpProviderClient | None = None) -> None:
        self._client = client

    @property
    def client(self) -> HttpProviderClient:
        if self._client is None:
            url = getattr(settings, "NUMO9_TAXPAY_STUB_URL", "")
            if not url:
                raise ProviderUnavailable(
                    "NUMO9_TAXPAY_STUB_URL is not set", code="taxproviders.not_configured"
                )
            self._client = HttpProviderClient(
                self.key, url, token=getattr(settings, "NUMO9_TAXPAY_STUB_TOKEN", "")
            )
        return self._client

    def quote(self, obligation: ObligationRef) -> Quote:
        _code, body = self.client.request(
            "POST",
            "/v1/quotes",
            operation="quote",
            json={"organisation": _organisation_id(), "amount_cents": obligation.amount_cents},
        )
        return Quote(
            self.key,
            int(body["amount_cents"]),
            int(body["fee_cents"]),
            obligation.currency,
            timezone.localdate(),
            note="Sandbox — no money moves.",
        )

    def _payment(self, body: dict[str, Any]) -> ProviderPayment:
        raw = str(body.get("status", ""))
        return ProviderPayment(
            self.key,
            str(body["ref"]),
            normalise(self.key, raw),
            raw,
            int(body["amount_cents"]),
            confirmation_no=str(body.get("confirmation_no") or ""),
            message=str(body.get("failure_reason") or ""),
        )

    def initiate(self, request: PaymentRequest, idempotency_key: str) -> ProviderPayment:
        _code, body = self.client.request(
            "POST",
            "/v1/payments",
            operation="initiate",
            idempotency_key=idempotency_key,
            json={
                "organisation": _organisation_id(),
                "obligation_id": request.obligation.obligation_id,
                "amount_cents": request.amount_cents,
                "request_hash": request_hash(request),
            },
        )
        return self._payment(body)

    def status(self, ref: str) -> ProviderStatus:
        _code, body = self.client.request("GET", f"/v1/payments/{ref}", operation="status")
        raw = str(body.get("status", ""))
        return ProviderStatus(
            ref,
            normalise(self.key, raw),
            raw,
            str(body.get("confirmation_no") or ""),
            str(body.get("failure_reason") or ""),
            timezone.now(),
        )

    def cancel(self, ref: str) -> CancelResult:
        _code, body = self.client.request("POST", f"/v1/payments/{ref}/cancel", operation="cancel")
        raw = str(body.get("status", ""))
        return CancelResult(
            ref, bool(body.get("cancelled")), normalise(self.key, raw), str(body.get("reason", ""))
        )

    def health(self) -> Health:
        try:
            client = self.client
        except ProviderUnavailable as error:
            return Health(self.key, ok=False, configured=False, message=str(error))
        started = timezone.now()
        try:
            client.request("GET", "/health", operation="health")
        except ProviderError as error:
            return Health(self.key, ok=False, configured=True, message=str(error))
        latency = int((timezone.now() - started).total_seconds() * 1000)
        return Health(self.key, ok=True, configured=True, latency_ms=latency)
