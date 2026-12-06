"""``StubTaxPaymentProvider`` (P-06-T07) — the sandbox adapter that drives the whole state
machine in CI and demos (initiated → submitted → confirmed / failed / cancelled / needs_review),
deterministic, respecting idempotency, with controls (``numo9.taxproviders.stub_engine``).

Its records live in the database (``StubSettings`` / ``StubPayment``) of the **current
organisation** (``numo9.tenancy.context.current_org``): every call runs inside the organisation's
context, as the tax-payment services and the poller do. It never touches the network.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, ClassVar

from django.db import transaction
from django.utils import timezone

from numo9.tenancy.context import current_org

from ..calls import request_hash
from ..interface import (
    CancelResult,
    Health,
    IdempotencyConflict,
    ObligationRef,
    PaymentRequest,
    ProviderPayment,
    ProviderRefused,
    ProviderStatus,
    ProviderUnavailable,
    Quote,
    TaxPaymentProvider,
    UnknownReference,
    normalise,
)
from ..stub_engine import Controls, StubEngine, StubError, StubRecord


def _organisation() -> Any:
    organisation = current_org()
    if organisation is None:
        raise ProviderUnavailable(
            "the sandbox provider runs in an organisation", code="taxproviders.stub.no_org"
        )
    return organisation


class DatabaseStore:
    """The engine's store on ``StubPayment`` / ``StubSettings`` (current organisation)."""

    def __init__(self, organisation: Any) -> None:
        self.organisation = organisation

    @staticmethod
    def _record(row: Any) -> StubRecord:
        return StubRecord(
            organisation=str(row.organisation.public_id),
            ref=row.ref,
            idempotency_key=row.idempotency_key,
            request_hash=row.request_hash,
            amount_cents=row.amount_cents,
            created_at=row.created_at,
            outcome=row.outcome,
            delay_seconds=row.delay_seconds,
            raw_status=row.raw_status,
            confirmation_no=row.confirmation_no,
            failure_reason=row.failure_reason,
            polls=row.polls,
            final_at=row.final_at,
            obligation_id=row.obligation_ref,
        )

    def by_key(self, organisation: str, key: str) -> StubRecord | None:
        from ..models import StubPayment

        row = StubPayment.objects.filter(idempotency_key=key).select_related("organisation").first()
        return None if row is None else self._record(row)

    def get(self, ref: str) -> StubRecord | None:
        from ..models import StubPayment

        row = StubPayment.objects.filter(ref=ref).select_related("organisation").first()
        return None if row is None else self._record(row)

    def save(self, record: StubRecord) -> None:
        from ..models import StubPayment

        values = {
            "idempotency_key": record.idempotency_key,
            "request_hash": record.request_hash,
            "obligation_ref": record.obligation_id[:120],
            "amount_cents": record.amount_cents,
            "raw_status": record.raw_status,
            "outcome": record.outcome,
            "delay_seconds": record.delay_seconds,
            "confirmation_no": record.confirmation_no,
            "failure_reason": record.failure_reason[:200],
            "polls": record.polls,
            "final_at": record.final_at,
        }
        updated = StubPayment.objects.filter(ref=record.ref).update(
            **values, updated_at=timezone.now()
        )
        if not updated:
            row = StubPayment(organisation=self.organisation, ref=record.ref, **values)
            row.save()
            StubPayment.objects.filter(pk=row.pk).update(created_at=record.created_at)

    def _settings(self) -> Any:
        from ..models import StubSettings

        found, _created = StubSettings.objects.get_or_create(organisation=self.organisation)
        return found

    def controls(self, organisation: str) -> Controls:
        row = self._settings()
        return Controls(
            delay_seconds=row.delay_seconds,
            forced_outcome=row.forced_outcome,
            fail_on_nth=row.fail_on_nth,
            fee_cents=row.fee_cents,
            refuse_cancel=row.refuse_cancel,
        )

    def count_initiate(self, organisation: str) -> int:
        from django.db.models import F

        from ..models import StubSettings

        row = self._settings()
        StubSettings.objects.filter(pk=row.pk).update(initiate_count=F("initiate_count") + 1)
        row.refresh_from_db(fields=["initiate_count"])
        return int(row.initiate_count)


def engine() -> tuple[StubEngine, Any]:
    organisation = _organisation()
    return StubEngine(DatabaseStore(organisation)), organisation


def _translate(error: StubError) -> Exception:
    if error.kind == "unavailable":
        return ProviderUnavailable(str(error), code="taxproviders.stub.outage", http_status=503)
    if error.kind == "unknown_ref":
        return UnknownReference(str(error))
    if error.kind == "conflict":
        return IdempotencyConflict(str(error))
    return ProviderRefused(str(error), code="taxproviders.stub.bad_request")


class StubTaxPaymentProvider(TaxPaymentProvider):
    key: ClassVar[str] = "stub"
    label: ClassVar[str] = "Sandbox provider (stub)"
    supports_cancel_after_submit: ClassVar[bool] = True
    supports_webhooks: ClassVar[bool] = True

    def quote(self, obligation: ObligationRef) -> Quote:
        stub, organisation = engine()
        today = timezone.localdate()
        answer = stub.quote(str(organisation.public_id), obligation.amount_cents, today)
        return Quote(
            self.key,
            obligation.amount_cents,
            int(str(answer["fee_cents"])),
            obligation.currency,
            today,
            note="Sandbox — no money moves.",
        )

    @staticmethod
    def payment(record: StubRecord, key: str = "stub") -> ProviderPayment:
        return ProviderPayment(
            key,
            record.ref,
            normalise(key, record.raw_status),
            record.raw_status,
            record.amount_cents,
            confirmation_no=record.confirmation_no,
            message=record.failure_reason,
        )

    def initiate(self, request: PaymentRequest, idempotency_key: str) -> ProviderPayment:
        stub, organisation = engine()
        # No transaction around it: the count of new initiates (fail_on_nth) stays counted when
        # the forced outage is raised.
        try:
            record = stub.initiate(
                str(organisation.public_id),
                idempotency_key,
                request_hash(request),
                request.amount_cents,
                timezone.now(),
                obligation_id=request.obligation.obligation_id,
            )
        except StubError as error:
            raise _translate(error) from error
        return self.payment(record, self.key)

    def _status(self, record: StubRecord, now: dt.datetime | None = None) -> ProviderStatus:
        return ProviderStatus(
            record.ref,
            normalise(self.key, record.raw_status),
            record.raw_status,
            record.confirmation_no,
            record.failure_reason,
            now or timezone.now(),
        )

    def status(self, ref: str) -> ProviderStatus:
        stub, _org = engine()
        now = timezone.now()
        try:
            with transaction.atomic():
                record = stub.status(ref, now)
        except StubError as error:
            raise _translate(error) from error
        return self._status(record, now)

    def cancel(self, ref: str) -> CancelResult:
        stub, _org = engine()
        try:
            with transaction.atomic():
                record, cancelled, reason = stub.cancel(ref, timezone.now())
        except StubError as error:
            raise _translate(error) from error
        return CancelResult(ref, cancelled, normalise(self.key, record.raw_status), reason)

    def force(self, ref: str, outcome: str) -> ProviderStatus:
        """Force one payment's outcome (control panel, P-06-T08)."""
        stub, _org = engine()
        try:
            with transaction.atomic():
                record = stub.force(ref, outcome, timezone.now())
        except StubError as error:
            raise _translate(error) from error
        return self._status(record)

    def health(self) -> Health:
        return Health(self.key, ok=True, configured=True, message="Sandbox — no money moves.")
