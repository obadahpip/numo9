"""Shared helpers of the tax-payment provider tests (P-06)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from numo9.taxproviders.interface import (
    CancelResult,
    ObligationRef,
    PaymentRequest,
    ProviderPayment,
    ProviderStatus,
    Quote,
    TaxPaymentProvider,
)
from numo9.tenancy.models import Organisation

BN = "123456782"
RT = f"{BN}RT0001"


class FakeProvider(TaxPaymentProvider):
    """A do-nothing adapter registered by tests (key ``fake``)."""

    key = "fake"
    label = "Fake"

    def quote(self, obligation: ObligationRef) -> Quote:
        return Quote(self.key, obligation.amount_cents, 0, "CAD", dt.date(2026, 10, 1))

    def initiate(self, request: PaymentRequest, idempotency_key: str) -> ProviderPayment:
        return ProviderPayment(self.key, idempotency_key, "initiated", "new", request.amount_cents)

    def status(self, ref: str) -> ProviderStatus:
        return ProviderStatus(ref, "submitted", "sent")

    def cancel(self, ref: str) -> CancelResult:
        return CancelResult(ref, True, "cancelled")


def org(name: str = "Maple & Pine Supply Co.", *, chart: bool = False) -> Organisation:
    """An organisation (with the Ontario chart when ``chart`` — slower)."""
    from numo9.ledger.template import load_template

    organisation = Organisation.objects.create(name=name)
    if chart:
        load_template(organisation, "ON")
    return organisation


def obligation(organisation: Organisation | None = None, **fields: Any) -> ObligationRef:
    values: dict[str, Any] = {
        "organisation_id": str(organisation.public_id) if organisation else "org-1",
        "obligation_id": "obl-1",
        "kind": "gst_hst",
        "agency": "cra",
        "program_account": RT,
        "period_start": dt.date(2026, 7, 1),
        "period_end": dt.date(2026, 9, 30),
        "due_date": dt.date(2026, 10, 31),
        "amount_cents": 123456,
    }
    values.update(fields)
    return ObligationRef(**values)


def request(organisation: Organisation | None = None, **fields: Any) -> PaymentRequest:
    amount = fields.pop("amount_cents", 123456)
    return PaymentRequest(
        obligation(organisation, **fields.pop("obligation", {})),
        amount,
        fields.pop("payment_date", dt.date(2026, 10, 20)),
        **fields,
    )


def route(organisation: Organisation, route: str, provider_key: str = "", **fields: Any) -> Any:
    from numo9.taxproviders.models import TaxPaymentRouteConfig
    from numo9.tenancy.context import org_context

    with org_context(organisation):
        config = TaxPaymentRouteConfig(
            organisation=organisation, route=route, provider_key=provider_key, **fields
        )
        config.save()
        return config
