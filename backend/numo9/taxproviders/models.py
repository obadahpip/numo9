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
(A-04). For the bank-file route (P-06-T11): ``bank_file_format`` — ``cpa005`` (a CPA 005 credit
file, built by the shared EFT service ``numo9.eft.service`` under ``bank_file_originator``, an
N-06 ``EFTOriginator`` of the organisation) or ``csv`` (the bank's bulk bill-payment CSV).

``ProviderCall`` (P-06-T05) — one row per call to a provider adapter (``numo9.taxproviders.calls``),
append-only: ``provider_key``, ``operation`` (quote / initiate / status / cancel / health /
webhook), the G-09 ``idempotency_key`` and the provider ``ref`` when known, ``request_hash``
(SHA-256 of the canonical request — the same key with another request is detectable),
``request`` (the request **redacted**: secrets by name, bank / card / SIN-shaped numbers by shape,
``numo9.security.scrubbing``), ``response`` (the raw response, **encrypted**, S-03
``EncryptedField``), ``outcome`` (ok / error / timeout), the normalised ``status``, ``error_code``,
``http_status``, ``latency_ms`` and ``attempt``. Rows are never changed or deleted by the
application.

``BankBillPaymentFile`` (P-06-T11) — a bill-payment file the bank-file provider built for one
payment: reference (``BF-…``), idempotency key, request hash, obligation, agency, program account,
period end, amount in cents, format, the raw status (``file_ready`` → ``downloaded`` →
``bank_processed`` / ``bank_rejected``, or ``withdrawn``), where the file is — the N-06 EFT file
store for CPA 005 (``eft_file``: encrypted, numbered, validated) or A-06 Documents for the CSV
(``document``) —, the file name and SHA-256, and when it was downloaded / confirmed with the
person's confirmation (bank reference) or the rejection reason.

``TrackedPayment`` (P-06-T13) — every payment initiated through ``numo9.taxproviders.service``,
as the provider last reported it: provider key + reference (unique together), idempotency key,
obligation, amount in cents, the normalised and raw status, confirmation number, failure reason,
when it was submitted, polled (``polls``, ``last_polled_at``) and when to poll next
(``next_poll_at`` — every 5 minutes for the first 24 hours, then hourly; empty once final), and
``final_at``. The poller (``numo9.taxproviders.poller``) and the webhook endpoint (P-06-T14)
update it and tell the listeners (G-09) about each change.

``ProviderWebhookEvent`` (P-06-T14) — each provider webhook event received with a valid
signature, once: provider + event id unique (a replay is answered "duplicate" and changes
nothing), the payment reference, the event's raw status, the SHA-256 of the body, the outcome
(``applied`` / ``unchanged``) and when it arrived.

``ProviderAccount`` (P-06-T18, **platform data**: one per provider key, the Platform Owner's —
ADR-0017 "credentials platform-level") — the provider's base URL, environment (sandbox /
production), ``credentials`` (API key / client secret… as JSON) and ``webhook_secret``, both
**encrypted** (S-03 ``EncryptedField``: the database holds ``n9e1:…`` only; audit diffs show
``{"masked": true}``), and ``active``. ``numo9.taxproviders.secrets`` reads them (falling back to
the environment settings) — the one place credentials are read in clear.

``StubSettings`` / ``StubPayment`` (P-06-T07) — the sandbox provider's own side, per
organisation: the controls (``delay_seconds``, ``forced_outcome``, ``fail_on_nth``, ``fee_cents``,
``refuse_cancel``, and the count of new initiates ``fail_on_nth`` counts) and the payments it holds
(reference, idempotency key, request hash, amount in cents, raw stub status, outcome, delay,
confirmation number, failure reason, polls). Only the stub adapter
(``numo9.taxproviders.adapters.stub``) and its control panel (P-06-T08) touch them.
"""

from __future__ import annotations

import uuid
from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.catalogue.models import PlatformAudited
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


class BankFileFormat(models.TextChoices):
    CPA005 = "cpa005", _("CPA 005 credit file")
    CSV = "csv", _("Bank bulk bill-payment CSV")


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
    bank_file_format = models.CharField(
        _("bank file format"),
        max_length=8,
        choices=BankFileFormat.choices,
        default=BankFileFormat.CPA005,
    )
    bank_file_originator = models.ForeignKey(
        "eft.EFTOriginator",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("EFT originator for the bank file"),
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
        if self.bank_file_format not in BankFileFormat.values:
            raise TaxProviderError.on(
                "bank_file_format",
                _("Choose a CPA 005 file or the bank's CSV."),
                "taxproviders.route.bank_file_format",
            )
        if self.bank_file_originator_id is not None:
            from numo9.eft.models import EFTOriginator

            originator = EFTOriginator._base_manager.filter(pk=self.bank_file_originator_id).first()
            if (
                originator is None
                or originator.organisation_id != self.organisation_id
                or originator.deleted_at is not None
            ):
                raise TaxProviderError.on(
                    "bank_file_originator",
                    _("Choose one of this organisation's EFT services."),
                    "taxproviders.route.originator",
                )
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


class BankFileStatus(models.TextChoices):
    FILE_READY = "file_ready", _("File ready")
    DOWNLOADED = "downloaded", _("Downloaded — upload it to your bank")
    BANK_PROCESSED = "bank_processed", _("Processed by the bank")
    BANK_REJECTED = "bank_rejected", _("Rejected by the bank")
    WITHDRAWN = "withdrawn", _("Withdrawn")


class BankBillPaymentFile(OrgOwnedModel):
    """A bill-payment file built for one payment (module docstring)."""

    ref = models.CharField(_("reference"), max_length=40, unique=True)
    idempotency_key = models.CharField(_("idempotency key"), max_length=120)
    request_hash = models.CharField(_("request hash"), max_length=64)
    obligation_ref = models.CharField(_("obligation"), max_length=120, blank=True)
    agency = models.CharField(_("agency"), max_length=3)
    program_account = models.CharField(_("program account"), max_length=20)
    period_end = models.DateField(_("period end"), null=True, blank=True)
    amount_cents = models.BigIntegerField(_("amount (cents)"))
    format = models.CharField(_("format"), max_length=8, choices=BankFileFormat.choices)
    raw_status = models.CharField(
        _("status"),
        max_length=16,
        choices=BankFileStatus.choices,
        default=BankFileStatus.FILE_READY,
    )
    eft_file = models.ForeignKey(
        "eft.EFTFile",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("CPA 005 file"),
    )
    document = models.ForeignKey(
        "files.Document",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("document"),
    )
    file_name = models.CharField(_("file name"), max_length=120)
    sha256 = models.CharField(_("SHA-256"), max_length=64)
    downloaded_at = models.DateTimeField(_("downloaded at"), null=True, blank=True)
    confirmed_at = models.DateTimeField(_("confirmed at"), null=True, blank=True)
    confirmation_no = models.CharField(_("confirmation number"), max_length=40, blank=True)
    failure_reason = models.CharField(_("failure reason"), max_length=200, blank=True)

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = _("bank bill-payment file")
        verbose_name_plural = _("bank bill-payment files")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "idempotency_key"), name="taxproviders_bankfile_key"
            ),
            models.CheckConstraint(
                condition=models.Q(amount_cents__gt=0), name="taxproviders_bankfile_amount"
            ),
            models.CheckConstraint(
                condition=models.Q(raw_status__in=BankFileStatus.values),
                name="taxproviders_bankfile_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(eft_file__isnull=False) | models.Q(document__isnull=False),
                name="taxproviders_bankfile_stored",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.ref} · {self.raw_status}"


class TrackedPayment(OrgOwnedModel):
    """A payment initiated through a provider, as last reported (module docstring)."""

    provider_key = models.CharField(_("provider"), max_length=40)
    ref = models.CharField(_("provider reference"), max_length=120)
    idempotency_key = models.CharField(_("idempotency key"), max_length=120)
    obligation_ref = models.CharField(_("obligation"), max_length=120, blank=True)
    amount_cents = models.BigIntegerField(_("amount (cents)"))
    status = models.CharField(_("normalised status"), max_length=16)
    raw_status = models.CharField(_("provider status"), max_length=40, blank=True)
    confirmation_no = models.CharField(_("confirmation number"), max_length=40, blank=True)
    failure_reason = models.CharField(_("failure reason"), max_length=200, blank=True)
    submitted_at = models.DateTimeField(_("submitted at"))
    last_polled_at = models.DateTimeField(_("last status check"), null=True, blank=True)
    next_poll_at = models.DateTimeField(_("next status check"), null=True, blank=True)
    polls = models.PositiveIntegerField(_("status checks"), default=0)
    final_at = models.DateTimeField(_("final at"), null=True, blank=True)

    class Meta:
        ordering = ("-submitted_at", "-id")
        verbose_name = _("tracked provider payment")
        verbose_name_plural = _("tracked provider payments")
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("next_poll_at",), name="taxproviders_tracked_poll_idx"),
        ]
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("provider_key", "ref"), name="taxproviders_tracked_ref_unique"
            ),
            models.UniqueConstraint(
                fields=("organisation", "provider_key", "idempotency_key"),
                name="taxproviders_tracked_key_unique",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.provider_key} {self.ref} · {self.status}"


class WebhookOutcome(models.TextChoices):
    APPLIED = "applied", _("Applied")
    UNCHANGED = "unchanged", _("No change")


class ProviderWebhookEvent(OrgOwnedModel):
    """A provider webhook event, received once (module docstring)."""

    provider_key = models.CharField(_("provider"), max_length=40)
    event_id = models.CharField(_("event ID"), max_length=120)
    ref = models.CharField(_("provider reference"), max_length=120)
    raw_status = models.CharField(_("provider status"), max_length=40, blank=True)
    body_sha256 = models.CharField(_("body SHA-256"), max_length=64)
    outcome = models.CharField(_("outcome"), max_length=10, choices=WebhookOutcome.choices)

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = _("provider webhook event")
        verbose_name_plural = _("provider webhook events")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("provider_key", "event_id"), name="taxproviders_webhook_event_once"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.provider_key} {self.event_id}"


class ProviderEnvironment(models.TextChoices):
    SANDBOX = "sandbox", _("Sandbox")
    PRODUCTION = "production", _("Production")


class ProviderAccount(PlatformAudited):
    """A provider's platform-level account and encrypted credentials (module docstring)."""

    public_id = models.UUIDField(_("public ID"), default=uuid.uuid4, unique=True, editable=False)
    provider_key = models.CharField(_("provider"), max_length=40, unique=True)
    environment = models.CharField(
        _("environment"),
        max_length=10,
        choices=ProviderEnvironment.choices,
        default=ProviderEnvironment.SANDBOX,
    )
    base_url = models.URLField(_("base URL"), blank=True)
    credentials = EncryptedField(_("credentials (encrypted)"), blank=True)
    webhook_secret = EncryptedField(_("webhook signing secret (encrypted)"), blank=True)
    active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ("provider_key",)
        verbose_name = _("provider account")
        verbose_name_plural = _("provider accounts")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(environment__in=ProviderEnvironment.values),
                name="taxproviders_account_environment_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.provider_key} ({self.environment})"

    def audit_label(self) -> str:
        return str(self)
