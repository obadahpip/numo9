"""Tax-payment provider data (P-06). Organisation data unless said otherwise.

``TaxPaymentRouteConfig`` (P-06-T04) — how an organisation pays its tax obligations from Numo9:

- ``route`` — ``provider`` (a payment service provider pays the CRA / Revenu Québec, P-06-T07 /
  T12), ``bank_file`` (Numo9 builds a bill-payment file the person uploads to online banking,
  P-06-T11) or ``assisted_only`` (pre-filled details + a deep link to CRA My Payment / Revenu
  Québec, then "record payment" — G-09). The assisted route is offered whatever the choice;
- ``provider_key`` — the adapter of the provider route (``numo9.taxproviders.registry``): kept
  empty for the other routes (``bank_file`` is the bank-file adapter's key by definition);
- ``source_account`` — the default bank account payments leave from (F-01 ``BankAccount`` of
  the organisation; each payment may choose another).

One live configuration per organisation; none means ``assisted_only``. Changes are audited
(A-04).

``ProviderCall`` (P-06-T05) — one row per call to a provider adapter (``numo9.taxproviders.calls``),
append-only: ``provider_key``, ``operation`` (quote / initiate / status / cancel / health /
webhook), the G-09 ``idempotency_key`` and the provider ``ref`` when known, ``request_hash``
(SHA-256 of the canonical request — the same key with another request is detectable),
``request`` (the request **redacted**: secrets by name, bank / card / SIN-shaped numbers by shape,
``numo9.security.scrubbing``), ``response`` (the raw response, **encrypted**, S-03
``EncryptedField``), ``outcome`` (ok / error / timeout), the normalised ``status``, ``error_code``,
``http_status``, ``latency_ms`` and ``attempt``. Rows are never changed or deleted by the
application.

``StubSettings`` / ``StubPayment`` (P-06-T07) — the sandbox provider's own side, per
organisation: the controls (``delay_seconds``, ``forced_outcome``, ``fail_on_nth``, ``fee_cents``,
``refuse_cancel``, and the count of new initiates ``fail_on_nth`` counts) and the payments it holds
(reference, idempotency key, request hash, amount in cents, raw stub status, outcome, delay,
confirmation number, failure reason, polls). Only the stub adapter
(``numo9.taxproviders.adapters.stub``) and its control panel (P-06-T08) touch them.
"""

from __future__ import annotations

from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.security.fields import EncryptedField
from numo9.tenancy.models import OrgOwnedModel


class TaxProviderError(ValidationError):
    """A refused change: ``{field: [error]}`` with stable ``taxproviders.…`` codes."""

    @classmethod
    def on(cls, field: str, message: Any, code: str, **params: Any) -> TaxProviderError:
        return cls({field: [ValidationError(message, code=code, params=params or None)]})


class Route(models.TextChoices):
    PROVIDER = "provider", _("Payment provider")
    BANK_FILE = "bank_file", _("Bank bill-payment file")
    ASSISTED_ONLY = "assisted_only", _("Assisted only (pay on the CRA or Revenu Québec site)")


BANK_FILE_KEY = "bank_file"


class TaxPaymentRouteConfig(AuditedModel, OrgOwnedModel):
    """The organisation's tax-payment route (module docstring)."""

    route = models.CharField(
        _("route"), max_length=16, choices=Route.choices, default=Route.ASSISTED_ONLY
    )
    provider_key = models.CharField(_("provider"), max_length=40, blank=True)
    source_account = models.ForeignKey(
        "banking.BankAccount",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("default bank account"),
    )

    class Meta:
        verbose_name = _("tax-payment route")
        verbose_name_plural = _("tax-payment routes")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation",),
                condition=models.Q(deleted_at__isnull=True),
                name="taxproviders_route_one_per_org",
            ),
            models.CheckConstraint(
                condition=models.Q(route__in=Route.values), name="taxproviders_route_valid"
            ),
            models.CheckConstraint(
                condition=~models.Q(route="provider") | ~models.Q(provider_key=""),
                name="taxproviders_route_provider_key",
            ),
        ]

    def __str__(self) -> str:
        return str(Route(self.route).label)

    def audit_label(self) -> str:
        return str(_("Tax-payment route"))

    @property
    def effective_provider_key(self) -> str:
        """The adapter key the route uses ("" for assisted only)."""
        if self.route == Route.PROVIDER:
            return self.provider_key
        if self.route == Route.BANK_FILE:
            return BANK_FILE_KEY
        return ""

    def clean(self) -> None:
        from .registry import registry

        if self.route not in Route.values:
            raise TaxProviderError.on(
                "route",
                _("Choose a payment provider, a bank file or assisted only."),
                "taxproviders.route.invalid",
            )
        if self.route == Route.PROVIDER:
            if not self.provider_key:
                raise TaxProviderError.on(
                    "provider_key",
                    _("Choose the payment provider."),
                    "taxproviders.route.provider_required",
                )
            if self.provider_key not in registry.provider_route_keys():
                raise TaxProviderError.on(
                    "provider_key",
                    _("%(key)s is not a payment provider Numo9 knows."),
                    "taxproviders.route.provider_unknown",
                    key=self.provider_key,
                )
        else:
            self.provider_key = ""
        if self.source_account_id is not None:
            from numo9.banking.models import BankAccount

            bank = BankAccount._base_manager.filter(pk=self.source_account_id).first()
            if (
                bank is None
                or bank.organisation_id != self.organisation_id
                or bank.deleted_at is not None
            ):
                raise TaxProviderError.on(
                    "source_account",
                    _("Choose one of this organisation's bank accounts."),
                    "taxproviders.route.source_account",
                )

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not kwargs.get("update_fields"):
            self.clean()
        super().save(*args, **kwargs)


class Operation(models.TextChoices):
    QUOTE = "quote", _("Quote")
    INITIATE = "initiate", _("Initiate")
    STATUS = "status", _("Status")
    CANCEL = "cancel", _("Cancel")
    HEALTH = "health", _("Health check")
    WEBHOOK = "webhook", _("Webhook")


class Outcome(models.TextChoices):
    OK = "ok", _("Succeeded")
    ERROR = "error", _("Error")
    TIMEOUT = "timeout", _("Timed out")


class ProviderCall(OrgOwnedModel):
    """One call to a provider adapter, append-only (module docstring)."""

    provider_key = models.CharField(_("provider"), max_length=40)
    operation = models.CharField(_("operation"), max_length=10, choices=Operation.choices)
    idempotency_key = models.CharField(_("idempotency key"), max_length=120, blank=True)
    provider_ref = models.CharField(_("provider reference"), max_length=120, blank=True)
    request_hash = models.CharField(_("request hash"), max_length=64, blank=True)
    request = models.JSONField(_("request (redacted)"), default=dict, blank=True)
    response = EncryptedField(_("response (encrypted)"), blank=True)
    outcome = models.CharField(_("outcome"), max_length=8, choices=Outcome.choices)
    status = models.CharField(_("normalised status"), max_length=16, blank=True)
    error_code = models.CharField(_("error code"), max_length=80, blank=True)
    http_status = models.PositiveSmallIntegerField(_("HTTP status"), null=True, blank=True)
    latency_ms = models.PositiveIntegerField(_("latency (ms)"), default=0)
    attempt = models.PositiveSmallIntegerField(_("attempt"), default=1)

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = _("provider call")
        verbose_name_plural = _("provider calls")
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=("organisation", "idempotency_key"), name="taxproviders_call_key_idx"
            ),
            models.Index(fields=("provider_key", "provider_ref"), name="taxproviders_call_ref_idx"),
        ]
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(operation__in=Operation.values),
                name="taxproviders_call_operation_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(outcome__in=Outcome.values),
                name="taxproviders_call_outcome_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.provider_key} {self.operation} {self.outcome}"

    @staticmethod
    def refuse_change() -> TaxProviderError:
        return TaxProviderError.on(
            "id",
            _("Provider calls are a log: they are never changed."),
            "taxproviders.call.log",
        )

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.pk is not None:
            raise self.refuse_change()
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise self.refuse_change()


class StubOutcome(models.TextChoices):
    CONFIRM = "confirm", _("Confirm")
    FAIL = "fail", _("Fail")
    PENDING = "pending", _("Stay pending")
    UNKNOWN = "unknown", _("Unknown status (needs review)")


class StubSettings(OrgOwnedModel):
    """The sandbox provider's controls for one organisation (module docstring)."""

    delay_seconds = models.PositiveIntegerField(_("delay before the outcome (seconds)"), default=0)
    forced_outcome = models.CharField(
        _("outcome of new payments"),
        max_length=8,
        choices=StubOutcome.choices,
        default=StubOutcome.CONFIRM,
    )
    fail_on_nth = models.PositiveIntegerField(
        _("fail the n-th new payment"),
        null=True,
        blank=True,
        help_text=_(
            "The n-th new initiate (counting from 1) answers as if the provider were down."
        ),
    )
    fee_cents = models.PositiveIntegerField(_("fee (cents)"), default=0)
    refuse_cancel = models.BooleanField(_("refuse cancellations"), default=False)
    initiate_count = models.PositiveIntegerField(_("new initiates so far"), default=0)

    class Meta:
        verbose_name = _("sandbox provider settings")
        verbose_name_plural = _("sandbox provider settings")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation",), name="taxproviders_stub_settings_org"
            ),
            models.CheckConstraint(
                condition=models.Q(forced_outcome__in=StubOutcome.values),
                name="taxproviders_stub_settings_outcome_valid",
            ),
        ]

    def __str__(self) -> str:
        return str(_("Sandbox provider settings"))


class StubPayment(OrgOwnedModel):
    """A payment the sandbox provider holds (module docstring)."""

    ref = models.CharField(_("reference"), max_length=40, unique=True)
    idempotency_key = models.CharField(_("idempotency key"), max_length=120)
    request_hash = models.CharField(_("request hash"), max_length=64)
    obligation_ref = models.CharField(_("obligation"), max_length=120, blank=True)
    amount_cents = models.BigIntegerField(_("amount (cents)"))
    raw_status = models.CharField(_("stub status"), max_length=24, default="pending")
    outcome = models.CharField(_("outcome"), max_length=8, choices=StubOutcome.choices)
    delay_seconds = models.PositiveIntegerField(_("delay (seconds)"), default=0)
    confirmation_no = models.CharField(_("confirmation number"), max_length=40, blank=True)
    failure_reason = models.CharField(_("failure reason"), max_length=200, blank=True)
    polls = models.PositiveIntegerField(_("status checks"), default=0)
    final_at = models.DateTimeField(_("final at"), null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = _("sandbox payment")
        verbose_name_plural = _("sandbox payments")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "idempotency_key"), name="taxproviders_stub_key_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(amount_cents__gt=0), name="taxproviders_stub_amount_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.ref} · {self.raw_status}"
