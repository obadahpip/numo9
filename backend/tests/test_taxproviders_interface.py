"""P-06-T02 — the ``TaxPaymentProvider`` interface: abstract methods, typed money (int cents),
dataclasses. Acceptance: mypy strict passes (run as a gate on numo9/taxproviders)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.taxproviders.interface import (
    CancelResult,
    ObligationRef,
    PaymentRequest,
    ProviderError,
    ProviderPayment,
    ProviderStatus,
    ProviderTimeout,
    ProviderUnavailable,
    Quote,
    TaxPaymentProvider,
    from_cents,
    to_cents,
)

D = dt.date


def obligation(**fields: object) -> ObligationRef:
    values: dict[str, object] = {
        "organisation_id": "org-1",
        "obligation_id": "obl-1",
        "kind": "gst_hst",
        "agency": "cra",
        "program_account": "123456782RT0001",
        "period_start": D(2026, 7, 1),
        "period_end": D(2026, 9, 30),
        "due_date": D(2026, 10, 31),
        "amount_cents": 123456,
    }
    values.update(fields)
    return ObligationRef(**values)  # type: ignore[arg-type]


def test_cents_round_trip_and_refusals() -> None:
    assert to_cents(Decimal("1234.56")) == 123456
    assert to_cents("0.01") == 1
    assert to_cents(10) == 1000
    assert from_cents(123456) == Decimal("1234.56")
    assert from_cents(5) == Decimal("0.05")
    with pytest.raises(ValueError, match="fraction of a cent"):
        to_cents(Decimal("1.005"))
    with pytest.raises(ValueError):
        to_cents("abc")
    with pytest.raises(ValueError):
        to_cents(Decimal("NaN"))
    with pytest.raises(TypeError):
        from_cents(1.5)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        from_cents(True)


def test_values_carry_int_cents_only() -> None:
    ref = obligation()
    assert ref.amount_cents == 123456
    with pytest.raises(TypeError):
        obligation(amount_cents=Decimal("1234.56"))
    with pytest.raises(ValueError):
        obligation(agency="irs")
    request = PaymentRequest(ref, 123456, D(2026, 10, 20))
    assert request.currency == "CAD"
    with pytest.raises(ValueError):
        PaymentRequest(ref, 0, D(2026, 10, 20))
    with pytest.raises(TypeError):
        PaymentRequest(ref, 12.5, D(2026, 10, 20))  # type: ignore[arg-type]
    quote = Quote("stub", 123456, 150, "CAD", D(2026, 10, 20))
    assert quote.total_cents == 123606


def test_provider_is_abstract_and_a_subclass_works() -> None:
    with pytest.raises(TypeError):
        TaxPaymentProvider()  # type: ignore[abstract]

    class Echo(TaxPaymentProvider):
        key = "echo"

        def quote(self, obligation: ObligationRef) -> Quote:
            return Quote(self.key, obligation.amount_cents, 0, "CAD", D(2026, 10, 1))

        def initiate(self, request: PaymentRequest, idempotency_key: str) -> ProviderPayment:
            return ProviderPayment(
                self.key, idempotency_key, "initiated", "NEW", request.amount_cents
            )

        def status(self, ref: str) -> ProviderStatus:
            return ProviderStatus(ref, "submitted", "SENT")

        def cancel(self, ref: str) -> CancelResult:
            return CancelResult(ref, False, "submitted", "too late")

    echo = Echo()
    assert echo.quote(obligation()).amount_cents == 123456
    payment = echo.initiate(PaymentRequest(obligation(), 100, D(2026, 10, 1)), "k1")
    assert (payment.ref, payment.amount_cents) == ("k1", 100)
    assert echo.health().ok
    assert "initiate" not in echo.idempotent_operations


def test_errors_have_codes_and_retry_hints() -> None:
    assert ProviderTimeout().retryable and ProviderTimeout().code == "taxproviders.timeout"
    assert ProviderUnavailable().retryable
    error = ProviderError("bad", code="taxproviders.custom", field="amount")
    assert (error.code, error.params, error.retryable) == (
        "taxproviders.custom",
        {"field": "amount"},
        False,
    )
