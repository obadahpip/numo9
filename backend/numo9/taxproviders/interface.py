"""The tax-payment provider interface (P-06-T02, ADR-0017) — what G-09 pays through.

``numo9.taxpayments`` (G-09) imports **only this module** of ``numo9.taxproviders``
(import-linter contract, P-06-T17): the adapters (``numo9.taxproviders.adapters``) stay
swappable without any G-09 change.

``TaxPaymentProvider`` (abstract):

- ``quote(obligation) → Quote`` — the provider's fee and earliest payment date for paying an
  obligation (nothing is reserved);
- ``initiate(request, idempotency_key) → ProviderPayment`` — start the payment. The key is the
  G-09 idempotency key: the same key twice returns the **same** payment (same ``ref``), never a
  second one; a timeout after initiate is followed by ``status``, never by a new key;
- ``status(ref) → ProviderStatus`` — where the payment is now;
- ``cancel(ref) → CancelResult`` — ask the provider to cancel; a provider may refuse (after
  submission most do) and says why;
- ``health() → Health`` — reachable / configured, for "Test connection" (P-06-T15) and the G-09
  pre-flight.

Statuses are ``PaymentStatus`` values (P-06-T03: ``normalise(provider_key, raw)``, unknown →
``needs_review``). Money crosses the boundary as **int cents** (``to_cents`` refuses a fraction
of a cent rather than round it away; ``from_cents`` gives the ``Decimal`` back). Errors are
``ProviderError`` subclasses carrying a stable ``code`` and whether retrying may help
(``retryable``).
"""

from __future__ import annotations

import datetime as dt
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, ClassVar

from .status import FINAL, PaymentStatus, is_final, normalise

#: Agencies a payment goes to.
CRA = "cra"
RQ = "rq"
AGENCIES: frozenset[str] = frozenset({CRA, RQ})

CENT = Decimal("0.01")


# ---- money ---------------------------------------------------------------------------------


def to_cents(amount: Decimal | int | str) -> int:
    """``Decimal("1234.56")`` → ``123456``. A fraction of a cent is refused (``ValueError``):
    amounts are never rounded at the boundary — the caller rounds by its own rule first."""
    try:
        value = Decimal(str(amount))
    except (InvalidOperation, ValueError) as error:
        raise ValueError(f"not an amount: {amount!r}") from error
    if not value.is_finite():
        raise ValueError(f"not an amount: {amount!r}")
    cents = value * 100
    if cents != cents.to_integral_value():
        raise ValueError(f"{amount} has a fraction of a cent")
    return int(cents)


def from_cents(cents: int) -> Decimal:
    """``123456`` → ``Decimal("1234.56")``."""
    if isinstance(cents, bool) or not isinstance(cents, int):
        raise TypeError("cents must be an int")
    return (Decimal(cents) / 100).quantize(CENT)


# ---- values --------------------------------------------------------------------------------


@dataclass(frozen=True)
class ObligationRef:
    """What is owed, as a provider needs to know it (built by G-09 from its ``TaxObligation``).

    ``kind`` — ``gst_hst``, ``qst``, ``payroll_remittance``, ``corp_instalment``,
    ``corp_balance``, ``prov_payroll``; ``agency`` — ``cra`` or ``rq``; ``program_account`` — the
    15-character program account (``123456782RT0001``) or the QST number; ``period_start`` /
    ``period_end`` — the period paid (an instalment has its due date as both); ``amount_cents`` —
    the balance owing."""

    organisation_id: str
    obligation_id: str
    kind: str
    agency: str
    program_account: str
    period_start: dt.date | None
    period_end: dt.date | None
    due_date: dt.date | None
    amount_cents: int
    currency: str = "CAD"

    def __post_init__(self) -> None:
        if self.agency not in AGENCIES:
            raise ValueError(f"unknown agency {self.agency!r}")
        _check_cents(self.amount_cents, allow_zero=True)


@dataclass(frozen=True)
class PaymentRequest:
    """One payment of (part of) an obligation. ``source_account`` is an opaque reference to the
    bank account it leaves from (the bank account's public id) — never an account number."""

    obligation: ObligationRef
    amount_cents: int
    payment_date: dt.date
    source_account: str = ""
    payer_name: str = ""
    currency: str = "CAD"
    memo: str = ""
    metadata: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _check_cents(self.amount_cents)


@dataclass(frozen=True)
class Quote:
    provider_key: str
    amount_cents: int
    fee_cents: int
    currency: str
    earliest_payment_date: dt.date
    expires_at: dt.datetime | None = None
    note: str = ""

    @property
    def total_cents(self) -> int:
        return self.amount_cents + self.fee_cents


@dataclass(frozen=True)
class ProviderPayment:
    """The provider's answer to ``initiate``: its reference and the normalised status."""

    provider_key: str
    ref: str
    status: str
    raw_status: str
    amount_cents: int
    currency: str = "CAD"
    confirmation_no: str = ""
    message: str = ""
    #: An artefact the person needs (the bank-file route: the stored file's document id).
    artifact: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ProviderStatus:
    ref: str
    status: str
    raw_status: str
    confirmation_no: str = ""
    failure_reason: str = ""
    checked_at: dt.datetime | None = None

    @property
    def final(self) -> bool:
        return is_final(self.status)


@dataclass(frozen=True)
class CancelResult:
    ref: str
    cancelled: bool
    status: str
    reason: str = ""


@dataclass(frozen=True)
class Health:
    provider_key: str
    ok: bool
    configured: bool
    message: str = ""
    latency_ms: int | None = None
    details: dict[str, Any] = field(default_factory=dict)


def _check_cents(value: int, *, allow_zero: bool = False) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("amounts are int cents at the provider boundary")
    if value < 0 or (value == 0 and not allow_zero):
        raise ValueError("amount must be more than 0 cents")


# ---- errors --------------------------------------------------------------------------------


class ProviderError(Exception):
    """A provider call that didn't succeed: ``code`` (``taxproviders.…``), a message for the log
    and ``retryable`` — whether the same call may succeed later (never a reason to re-initiate
    with a new key)."""

    retryable: ClassVar[bool] = False
    default_code: ClassVar[str] = "taxproviders.error"

    def __init__(self, message: str = "", *, code: str = "", **params: Any) -> None:
        self.code = code or self.default_code
        self.params = params
        super().__init__(message or self.code)


class ProviderTimeout(ProviderError):
    """No answer within the timeout: the outcome is **unknown** — poll ``status``."""

    retryable = True
    default_code = "taxproviders.timeout"


class ProviderUnavailable(ProviderError):
    """Not reachable, or not configured (no credentials, flag off)."""

    retryable = True
    default_code = "taxproviders.unavailable"


class ProviderRefused(ProviderError):
    """The provider refused the request (bad program account, amount, date…)."""

    default_code = "taxproviders.refused"


class UnknownReference(ProviderError):
    default_code = "taxproviders.unknown_reference"


class IdempotencyConflict(ProviderError):
    """The same key was used for a different request (amount or obligation)."""

    default_code = "taxproviders.idempotency_conflict"


# ---- the interface -------------------------------------------------------------------------


class TaxPaymentProvider(ABC):
    """One way to pay the CRA / Revenu Québec (module docstring)."""

    key: ClassVar[str]
    label: ClassVar[str] = ""
    #: The provider may cancel a payment it already submitted (most may not).
    supports_cancel_after_submit: ClassVar[bool] = False
    #: The provider pushes status changes to the webhook endpoint (P-06-T14).
    supports_webhooks: ClassVar[bool] = False
    #: Operations safe to retry (an initiate is retried only with the same idempotency key).
    idempotent_operations: ClassVar[frozenset[str]] = frozenset({"quote", "status", "health"})

    @abstractmethod
    def quote(self, obligation: ObligationRef) -> Quote: ...

    @abstractmethod
    def initiate(self, request: PaymentRequest, idempotency_key: str) -> ProviderPayment: ...

    @abstractmethod
    def status(self, ref: str) -> ProviderStatus: ...

    @abstractmethod
    def cancel(self, ref: str) -> CancelResult: ...

    def health(self) -> Health:
        return Health(self.key, ok=True, configured=True)


# ---- resolution (P-06-T04) — G-09 reaches the registry through these only ---------------------


def resolve_route(organisation: Any) -> Any:
    """The organisation's route and adapter: ``registry.Resolution`` (route, provider or None
    for assisted only, provider key, default source account). Raises ``ProviderUnavailable`` when
    the configured adapter is unknown or its flag is off for the organisation."""
    from .registry import registry

    return registry.resolve(organisation)


def parse_program_account(value: str, *, obligation: str | None = None) -> Any:
    """The validated program account (P-06-T06 ``program_accounts.parse``) or a
    ``ValidationError`` with a ``taxproviders.account.*`` code and a fix-it message."""
    from .program_accounts import parse

    return parse(value, obligation=obligation)


def remittance_reference(account: Any, period_end: dt.date | None) -> str:
    from . import program_accounts

    return program_accounts.remittance_reference(account, period_end)


def initiate_tracked(
    organisation: Any, provider: TaxPaymentProvider, request: PaymentRequest, key: str
) -> ProviderPayment:
    """Initiate through the gateway (logged, idempotent per key, tracked for the poller and
    webhooks — ``service.initiate``); the provider's answer."""
    from .service import initiate

    payment, _tracked = initiate(organisation, provider, request, key)
    return payment


def refresh_status(organisation: Any, provider_key: str, ref: str) -> None:
    """Ask the provider now (logged; a change reaches the status listeners)."""
    from .service import status

    status(organisation, provider_key, ref, source="action")


def cancel_payment(organisation: Any, provider_key: str, ref: str) -> CancelResult:
    from .service import cancel

    return cancel(organisation, provider_key, ref)


def _apply_bank_file(organisation: Any, ref: str, result: ProviderStatus) -> None:
    from .service import apply_status, tracked_payment

    tracked = tracked_payment(organisation, "bank_file", ref)
    if tracked is not None:
        apply_status(tracked, result, "action")


def bank_file_download(organisation: Any, ref: str, user: Any = None) -> tuple[str, bytes]:
    """The bank file (name, bytes): downloading it makes the payment *submitted* (P-06-T11);
    the change reaches the status listeners."""
    from numo9.tenancy.context import org_context

    provider = get_provider("bank_file")
    with org_context(organisation):
        name, content = provider.download(ref, user)  # type: ignore[attr-defined]
        result = provider.status(ref)
    _apply_bank_file(organisation, ref, result)
    return name, content


def bank_file_confirm(organisation: Any, ref: str, confirmation: str) -> ProviderStatus:
    """The person confirms the bank processed the file: *confirmed* with their bank reference;
    the change reaches the status listeners (posting)."""
    from numo9.tenancy.context import org_context

    provider = get_provider("bank_file")
    with org_context(organisation):
        result: ProviderStatus = provider.confirm(ref, confirmation)  # type: ignore[attr-defined]
    _apply_bank_file(organisation, ref, result)
    return result


def add_status_listener(listener: Any) -> None:
    """Register a callable receiving every provider status change (``service.StatusChange``:
    organisation_id, provider_key, ref, idempotency_key, previous, status, raw_status,
    confirmation_no, failure_reason, source). G-09 registers here."""
    from .service import STATUS_LISTENERS

    if listener not in STATUS_LISTENERS:
        STATUS_LISTENERS.append(listener)


def get_provider(key: str) -> TaxPaymentProvider:
    """An adapter instance by key (``ProviderUnavailable`` when unknown)."""
    from .registry import registry

    return registry.get(key)


__all__ = [
    "AGENCIES",
    "CRA",
    "FINAL",
    "RQ",
    "CancelResult",
    "Health",
    "IdempotencyConflict",
    "ObligationRef",
    "PaymentStatus",
    "PaymentRequest",
    "ProviderError",
    "ProviderPayment",
    "ProviderRefused",
    "ProviderStatus",
    "ProviderTimeout",
    "ProviderUnavailable",
    "Quote",
    "TaxPaymentProvider",
    "UnknownReference",
    "from_cents",
    "add_status_listener",
    "bank_file_confirm",
    "bank_file_download",
    "cancel_payment",
    "get_provider",
    "initiate_tracked",
    "refresh_status",
    "is_final",
    "normalise",
    "parse_program_account",
    "remittance_reference",
    "resolve_route",
    "to_cents",
]
