"""The sandbox provider's engine (P-06-T07) — pure Python, no Django, no network.

The same engine runs inside Numo9 (``adapters.stub.StubTaxPaymentProvider``, records in the
database) and behind the HTTP stub server (``numo9.taxproviders.stubserver``, records in memory,
P-06-T09), so both paths behave identically.

**Deterministic.** A payment's reference is derived from the organisation and the idempotency key
(``STUB-`` + 12 hex digits of a SHA-256), its confirmation number from the reference; the same
key twice returns the same payment (a different request under the same key is an
``IdempotencyConflict``). Time comes from the ``now`` the caller passes.

**Life cycle** (raw stub words, normalised by ``data/status_map.json``):

- ``initiate`` → ``pending`` (*submitted*: the stub sends at once);
- ``status`` → still ``pending`` until ``delay_seconds`` have passed since the payment was
  created, then the outcome: ``accepted`` (*confirmed*, with the confirmation number),
  ``rejected`` (*failed*, with a reason), ``on_hold_by_agency`` (an unknown word →
  *needs_review*) or ``pending`` for ever (the "pending forever" edge case);
- ``cancel`` → ``voided`` (*cancelled*) while not final; refused once final (the stub may cancel
  a submitted payment: ``supports_cancel_after_submit``).

**Controls** (``Controls``): ``delay_seconds``, ``forced_outcome`` (confirm / fail / pending /
unknown, for new payments), ``fail_on_nth`` (the n-th *new* initiate — counting from 1 — raises
``ProviderUnavailable``, a provider outage; replays of existing keys are not counted),
``fee_cents`` (the quote's fee), ``refuse_cancel``. A payment's outcome can also be forced one by
one (``force``, the control panel of P-06-T08).
"""

from __future__ import annotations

import datetime as dt
import hashlib
from dataclasses import dataclass, field, replace
from typing import Protocol

OUTCOMES = ("confirm", "fail", "pending", "unknown")
RAW_FOR_OUTCOME = {
    "confirm": "accepted",
    "fail": "rejected",
    "pending": "pending",
    "unknown": "on_hold_by_agency",
}
FINAL_RAW = frozenset({"accepted", "rejected", "voided"})


class StubError(Exception):
    def __init__(self, kind: str, message: str) -> None:
        self.kind = kind  # "unavailable" | "unknown_ref" | "conflict" | "bad_request"
        super().__init__(message)


@dataclass(frozen=True)
class Controls:
    delay_seconds: int = 0
    forced_outcome: str = "confirm"
    fail_on_nth: int | None = None
    fee_cents: int = 0
    refuse_cancel: bool = False


@dataclass
class StubRecord:
    organisation: str
    ref: str
    idempotency_key: str
    request_hash: str
    amount_cents: int
    created_at: dt.datetime
    outcome: str
    delay_seconds: int
    raw_status: str = "pending"
    confirmation_no: str = ""
    failure_reason: str = ""
    polls: int = 0
    final_at: dt.datetime | None = None
    obligation_id: str = ""
    meta: dict[str, str] = field(default_factory=dict)


class StubStore(Protocol):
    def by_key(self, organisation: str, key: str) -> StubRecord | None: ...

    def get(self, ref: str) -> StubRecord | None: ...

    def save(self, record: StubRecord) -> None: ...

    def controls(self, organisation: str) -> Controls: ...

    def count_initiate(self, organisation: str) -> int:
        """Count one new initiate for the organisation; the count including this one."""
        ...


def reference(organisation: str, key: str) -> str:
    digest = hashlib.sha256(f"{organisation}:{key}".encode()).hexdigest()
    return f"STUB-{digest[:12].upper()}"


def confirmation(ref: str) -> str:
    digest = hashlib.sha256(f"confirm:{ref}".encode()).hexdigest()
    return f"{int(digest[:10], 16) % 10**10:010d}"


class StubEngine:
    def __init__(self, store: StubStore) -> None:
        self.store = store

    def quote(self, organisation: str, amount_cents: int, today: dt.date) -> dict[str, object]:
        controls = self.store.controls(organisation)
        return {
            "amount_cents": amount_cents,
            "fee_cents": controls.fee_cents,
            "earliest_payment_date": today.isoformat(),
        }

    def initiate(
        self,
        organisation: str,
        key: str,
        request_hash: str,
        amount_cents: int,
        now: dt.datetime,
        *,
        obligation_id: str = "",
    ) -> StubRecord:
        if not key:
            raise StubError("bad_request", "an idempotency key is required")
        if amount_cents <= 0:
            raise StubError("bad_request", "amount must be more than 0 cents")
        existing = self.store.by_key(organisation, key)
        if existing is not None:
            if existing.request_hash != request_hash:
                raise StubError("conflict", "idempotency key reused with another request")
            return existing
        controls = self.store.controls(organisation)
        count = self.store.count_initiate(organisation)
        if controls.fail_on_nth is not None and count == controls.fail_on_nth:
            raise StubError("unavailable", f"forced outage on initiate #{count}")
        outcome = controls.forced_outcome if controls.forced_outcome in OUTCOMES else "confirm"
        record = StubRecord(
            organisation=organisation,
            ref=reference(organisation, key),
            idempotency_key=key,
            request_hash=request_hash,
            amount_cents=amount_cents,
            created_at=now,
            outcome=outcome,
            delay_seconds=max(0, controls.delay_seconds),
            obligation_id=obligation_id,
        )
        self.store.save(record)
        return record

    def _get(self, ref: str) -> StubRecord:
        record = self.store.get(ref)
        if record is None:
            raise StubError("unknown_ref", f"unknown payment {ref}")
        return record

    def status(self, ref: str, now: dt.datetime) -> StubRecord:
        record = self._get(ref)
        if record.raw_status in FINAL_RAW:
            return record
        record.polls += 1
        due = record.created_at + dt.timedelta(seconds=record.delay_seconds)
        if now >= due and record.outcome != "pending":
            self._settle(record, record.outcome, now)
        self.store.save(record)
        return record

    def _settle(self, record: StubRecord, outcome: str, now: dt.datetime) -> None:
        record.raw_status = RAW_FOR_OUTCOME[outcome]
        if outcome == "confirm":
            record.confirmation_no = confirmation(record.ref)
            record.final_at = now
        elif outcome == "fail":
            record.failure_reason = "Rejected by the sandbox (forced outcome)."
            record.final_at = now

    def cancel(self, ref: str, now: dt.datetime) -> tuple[StubRecord, bool, str]:
        record = self._get(ref)
        if record.raw_status in FINAL_RAW:
            return record, False, f"the payment is already {record.raw_status}"
        if self.store.controls(record.organisation).refuse_cancel:
            return record, False, "the sandbox refuses cancellations (control)"
        record.raw_status = "voided"
        record.final_at = now
        self.store.save(record)
        return record, True, ""

    def force(self, ref: str, outcome: str, now: dt.datetime) -> StubRecord:
        """Force one payment's outcome now (control panel): confirm / fail / pending / unknown."""
        if outcome not in OUTCOMES:
            raise StubError("bad_request", f"unknown outcome {outcome}")
        record = self._get(ref)
        if record.raw_status in FINAL_RAW:
            raise StubError("bad_request", f"the payment is already {record.raw_status}")
        record = replace(record, outcome=outcome)
        if outcome == "pending":
            record.raw_status = "pending"
            record.delay_seconds = 0
        else:
            self._settle(record, outcome, now)
        self.store.save(record)
        return record


class MemoryStore:
    """Records in memory (the HTTP stub server, tests)."""

    def __init__(self, controls: Controls | None = None) -> None:
        self.records: dict[str, StubRecord] = {}
        self.default_controls = controls or Controls()
        self.per_org: dict[str, Controls] = {}
        self.counts: dict[str, int] = {}

    def by_key(self, organisation: str, key: str) -> StubRecord | None:
        return self.records.get(reference(organisation, key))

    def get(self, ref: str) -> StubRecord | None:
        return self.records.get(ref)

    def save(self, record: StubRecord) -> None:
        self.records[record.ref] = record

    def controls(self, organisation: str) -> Controls:
        return self.per_org.get(organisation, self.default_controls)

    def count_initiate(self, organisation: str) -> int:
        self.counts[organisation] = self.counts.get(organisation, 0) + 1
        return self.counts[organisation]
