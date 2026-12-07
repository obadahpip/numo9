"""P-06-T10 — the HTTP client base (httpx, 10 s timeout, tenacity retries on idempotent
operations, mTLS option, signing hook). Acceptance (respx): a timeout raises a typed error; no
retry on initiate without a key. Plus the stub_http adapter end to end against the real
provider-stub server (P-06-T09)."""

from __future__ import annotations

import ssl
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
import respx
from django.test import override_settings

from numo9.taxproviders.adapters.http import (
    HttpProviderClient,
    ProviderAuthError,
    StubHttpProvider,
    should_retry,
)
from numo9.taxproviders.interface import (
    IdempotencyConflict,
    ProviderError,
    ProviderRefused,
    ProviderTimeout,
    ProviderUnavailable,
    UnknownReference,
)
from numo9.taxproviders.registry import registry
from numo9.taxproviders.stubserver import serve
from numo9.tenancy.context import org_context
from tests.taxprovider_helpers import obligation, org, request

BASE = "https://provider.test"
TOKEN = "tok"  # noqa: S105 (test fixture)


def client(**kwargs: Any) -> HttpProviderClient:
    kwargs.setdefault("sleep", lambda _seconds: None)
    return HttpProviderClient("prov", BASE, **kwargs)


def test_default_timeout_is_ten_seconds() -> None:
    assert HttpProviderClient("prov", BASE).timeout == 10.0
    assert client(timeout=2).timeout == 2.0


@respx.mock
def test_timeout_raises_typed_error_and_status_is_retried() -> None:
    route = respx.get(f"{BASE}/v1/payments/R1").mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(ProviderTimeout) as error:
        client(max_attempts=3).request("GET", "/v1/payments/R1", operation="status")
    assert error.value.retryable and error.value.code == "taxproviders.timeout"
    assert route.call_count == 3  # idempotent: retried with backoff


@respx.mock
def test_no_retry_on_initiate_without_key() -> None:
    route = respx.post(f"{BASE}/v1/payments").mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(ProviderTimeout):
        client(max_attempts=3).request("POST", "/v1/payments", operation="initiate", json={})
    assert route.call_count == 1
    assert not should_retry("initiate", "")
    assert should_retry("initiate", "org:obl:100:1") and should_retry("cancel", "")


@respx.mock
def test_initiate_with_key_is_retried_with_the_same_key_header() -> None:
    route = respx.post(f"{BASE}/v1/payments").mock(
        side_effect=[
            httpx.Response(503, json={"error": "down"}),
            httpx.Response(201, json={"ref": "R1"}),
        ]
    )
    code, body = client().request(
        "POST", "/v1/payments", operation="initiate", json={}, idempotency_key="k-1"
    )
    assert (code, body, route.call_count) == (201, {"ref": "R1"}, 2)
    assert {c.request.headers["Idempotency-Key"] for c in route.calls} == {"k-1"}


@respx.mock
@pytest.mark.parametrize(
    ("status", "error", "code", "calls"),
    [
        (500, ProviderUnavailable, "taxproviders.http.server", 3),
        (429, ProviderUnavailable, "taxproviders.http.server", 3),
        (401, ProviderAuthError, "taxproviders.http.auth", 1),
        (404, UnknownReference, "taxproviders.unknown_reference", 1),
        (409, IdempotencyConflict, "taxproviders.idempotency_conflict", 1),
        (422, ProviderRefused, "taxproviders.http.refused", 1),
    ],
)
def test_error_mapping(status: int, error: type[ProviderError], code: str, calls: int) -> None:
    route = respx.get(f"{BASE}/x").mock(return_value=httpx.Response(status, json={"message": "m"}))
    with pytest.raises(error) as raised:
        client().request("GET", "/x", operation="status")
    assert raised.value.code == code and route.call_count == calls
    assert raised.value.params.get("http_status") == status


@respx.mock
def test_bad_body_and_connection_error() -> None:
    respx.get(f"{BASE}/bad").mock(return_value=httpx.Response(200, text="<html>"))
    with pytest.raises(ProviderError) as error:
        client().request("GET", "/bad", operation="status")
    assert error.value.code == "taxproviders.http.bad_response"
    respx.get(f"{BASE}/down").mock(side_effect=httpx.ConnectError("refused"))
    with pytest.raises(ProviderUnavailable) as down:
        client(max_attempts=2).request("GET", "/down", operation="health")
    assert down.value.code == "taxproviders.http.unreachable"


@respx.mock
def test_signing_hook_and_token() -> None:
    route = respx.post(f"{BASE}/sign").mock(return_value=httpx.Response(200, json={}))

    def signer(outgoing: httpx.Request) -> None:
        outgoing.headers["X-Signature"] = "sig:" + outgoing.content.decode()

    client(signer=signer, token=TOKEN).request("POST", "/sign", operation="quote", json={"a": 1})
    sent = route.calls.last.request
    assert sent.headers["X-Signature"] == 'sig:{"a":1}'
    assert sent.headers["Authorization"] == f"Bearer {TOKEN}"


def test_mtls_option_loads_the_client_certificate(monkeypatch: pytest.MonkeyPatch) -> None:
    loaded: list[tuple[str, ...]] = []
    monkeypatch.setattr(
        ssl.SSLContext, "load_cert_chain", lambda self, *files: loaded.append(files)
    )
    mtls = client(client_cert=("/certs/numo9.pem", "/certs/numo9.key"))
    assert isinstance(mtls.verify, ssl.SSLContext)
    assert loaded == [("/certs/numo9.pem", "/certs/numo9.key")]


# ---- stub_http end to end -------------------------------------------------------------------


@pytest.fixture
def stub_server() -> Iterator[str]:
    running = serve("127.0.0.1", 0, token=TOKEN)
    url = f"http://127.0.0.1:{running.server_address[1]}"
    with override_settings(NUMO9_TAXPAY_STUB_URL=url, NUMO9_TAXPAY_STUB_TOKEN=TOKEN):
        yield url
    running.shutdown()
    running.server_close()


@pytest.mark.django_db
def test_stub_http_adapter_against_the_provider_stub(stub_server: str) -> None:
    a = org()
    adapter = registry.get("stub_http")
    assert isinstance(adapter, StubHttpProvider)
    with org_context(a):
        assert adapter.health().ok
        assert adapter.quote(obligation(a)).fee_cents == 0
        payment = adapter.initiate(request(a), "k-http-1")
        assert (payment.status, payment.amount_cents) == ("submitted", 123456)
        assert adapter.initiate(request(a), "k-http-1").ref == payment.ref
        with pytest.raises(IdempotencyConflict):
            adapter.initiate(request(a, amount_cents=5), "k-http-1")
        done = adapter.status(payment.ref)
        assert (done.status, done.raw_status) == ("confirmed", "accepted")
        assert done.confirmation_no
        refused = adapter.cancel(payment.ref)
        assert (refused.cancelled, refused.status) == (False, "confirmed")
        with pytest.raises(UnknownReference):
            adapter.status("STUB-NOPE")


@pytest.mark.django_db
def test_stub_http_not_configured() -> None:
    with override_settings(NUMO9_TAXPAY_STUB_URL=""):
        health = StubHttpProvider().health()
    assert (health.ok, health.configured) == (False, False)
