"""P-06-T05 — the ProviderCall log. Acceptance: every call logged; secrets redacted."""

from __future__ import annotations

import json
from typing import Any

import pytest
from django.db import connection

from numo9.taxproviders.calls import call, redact, request_hash
from numo9.taxproviders.interface import ProviderRefused, ProviderTimeout
from numo9.taxproviders.models import ProviderCall, TaxProviderError
from numo9.tenancy.context import org_context
from tests.item_helpers import rls_flags
from tests.taxprovider_helpers import FakeProvider, org, request

pytestmark = pytest.mark.django_db


def rows(organisation: Any) -> list[ProviderCall]:
    with org_context(organisation):
        return list(ProviderCall.objects.order_by("id"))


def test_migration_and_rls() -> None:
    assert rls_flags("taxproviders_providercall") == (True, True)


def test_every_call_is_logged_with_outcome_status_and_latency() -> None:
    a = org()
    provider = FakeProvider()
    payment_request = request(a)
    payment = call(
        provider,
        "initiate",
        lambda: provider.initiate(payment_request, "k-1"),
        organisation=a,
        idempotency_key="k-1",
        request=payment_request,
    )
    call(provider, "status", lambda: provider.status(payment.ref), organisation=a, ref="k-1")
    with pytest.raises(ProviderTimeout):
        call(provider, "status", _raise(ProviderTimeout("slow")), organisation=a, ref="k-1")
    with pytest.raises(ProviderRefused):
        call(
            provider,
            "cancel",
            _raise(ProviderRefused("no", code="taxproviders.stub.too_late", http_status=409)),
            organisation=a,
            ref="k-1",
        )
    logged = rows(a)
    assert [(r.operation, r.outcome, r.status, r.error_code) for r in logged] == [
        ("initiate", "ok", "initiated", ""),
        ("status", "ok", "submitted", ""),
        ("status", "timeout", "", "taxproviders.timeout"),
        ("cancel", "error", "", "taxproviders.stub.too_late"),
    ]
    first = logged[0]
    assert (first.provider_key, first.idempotency_key, first.provider_ref) == ("fake", "k-1", "k-1")
    assert first.request_hash == request_hash(payment_request)
    assert json.loads(first.response)["amount_cents"] == 123456
    assert logged[3].http_status == 409
    assert all(r.latency_ms >= 0 for r in logged)


def test_secrets_are_redacted_and_the_response_encrypted() -> None:
    a = org()
    provider = FakeProvider()
    secret_request = {
        "api_key": "sk_live_abcdef0123456789",
        "Authorization": "Bearer abc.def.ghi",
        "payee": {"institution": "003", "transit": "12345", "account": "1234567", "name": "CRA"},
        "note": "pay from 00312-003-1234567 card 4111 1111 1111 1111",
        "amount_cents": 1500,
    }
    call(
        provider,
        "quote",
        lambda: "quoted",
        organisation=a,
        request=secret_request,
    )
    row = rows(a)[0]
    stored = json.dumps(row.request)
    for secret in ("sk_live", "Bearer", "1234567", "4111", "12345"):
        assert secret not in stored
    assert row.request["amount_cents"] == 1500
    assert row.request["payee"] == {
        "institution": "[REDACTED]",
        "transit": "[REDACTED]",
        "account": "[REDACTED]",
        "name": "CRA",
    }
    with connection.cursor() as cursor:
        cursor.execute("SELECT response FROM taxproviders_providercall WHERE id = %s", [row.pk])
        raw = cursor.fetchone()[0]
    assert raw.startswith("n9e1:") and "quoted" not in raw
    assert redact({"password": "x", "ok": 1}) == {"password": "[REDACTED]", "ok": 1}


def test_log_rows_never_change() -> None:
    a = org()
    call(FakeProvider(), "health", lambda: "ok", organisation=a)
    row = rows(a)[0]
    with org_context(a):
        row.outcome = "error"
        with pytest.raises(TaxProviderError):
            row.save()
        with pytest.raises(TaxProviderError):
            row.delete()


def _raise(error: Exception) -> Any:
    def fn() -> Any:
        raise error

    return fn
