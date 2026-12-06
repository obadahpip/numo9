"""Models of the public API (W-01, ADR-0019).

- ``ApiKey`` (T04) — an organisation's API key: name, public prefix, keyed hash of the secret
  (the key itself is never stored), scopes, mode (live / test), who created it, when it was last
  used, when and by whom it was revoked, an optional expiry.
- ``WebhookEndpoint`` / ``WebhookDelivery`` (T22) — signed webhook endpoints and the delivery log.
"""

from __future__ import annotations

from typing import Any, ClassVar

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.security.fields import EncryptedField
from numo9.tenancy.models import OrgOwnedModel

from . import keys
from .scopes import unknown


class KeyMode(models.TextChoices):
    LIVE = "live", _("Live")
    TEST = "test", _("Test (sandbox only)")


class ApiKey(AuditedModel, OrgOwnedModel):
    """An API key of one organisation (W-01-T04).

    The plain key ``n9_<mode>_<prefix>_<secret>`` is returned once by ``issue()`` and never
    stored: ``key_hash`` is HMAC-SHA256 of the secret with the server pepper (``keys``).
    ``prefix`` is public and unique — authentication finds the key by it (T05).

    No row-level security on this table, by design: authentication must find the key **before**
    the organisation is known (the key names it). The row holds no business data — a name, a
    prefix, a hash, scopes — and every other read goes through the organisation-scoped manager.
    """

    audit_masked = frozenset({"key_hash"})
    audit_exclude = frozenset({"last_used_at"})  # every call would write a history line

    name = models.CharField(_("name"), max_length=100)
    prefix = models.CharField(_("prefix"), max_length=keys.PREFIX_LENGTH, unique=True)
    key_hash = models.CharField(_("key hash"), max_length=64, editable=False)
    scopes = ArrayField(
        models.CharField(max_length=40), verbose_name=_("scopes"), default=list, blank=True
    )
    mode = models.CharField(_("mode"), max_length=8, choices=KeyMode.choices, default=KeyMode.LIVE)
    last_used_at = models.DateTimeField(_("last used"), null=True, blank=True)
    expires_at = models.DateTimeField(_("expires"), null=True, blank=True)
    revoked_at = models.DateTimeField(_("revoked"), null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("revoked by"),
    )

    class Meta:
        ordering = ("-created_at", "pk")
        verbose_name = _("API key")
        verbose_name_plural = _("API keys")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(mode__in=KeyMode.values), name="public_api_key_mode_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(key_hash__regex=r"^[0-9a-f]{64}$"),
                name="public_api_key_hash_is_sha256",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["organisation", "-created_at"], name="public_api_key_org_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.display_prefix})"

    @property
    def display_prefix(self) -> str:
        return f"n9_{self.mode}_{self.prefix}…"

    @property
    def is_active(self) -> bool:
        now = timezone.now()
        return self.revoked_at is None and (self.expires_at is None or self.expires_at > now)

    def clean(self) -> None:
        errors: dict[str, list[Any]] = {}
        if not self.name.strip():
            errors["name"] = [ValidationError(_("Give the key a name."), code="required")]
        bad = unknown(list(self.scopes))
        if bad:
            errors["scopes"] = [
                ValidationError(
                    _("Unknown scope: %(scopes)s."),
                    code="public_api.key.unknown_scope",
                    params={"scopes": ", ".join(bad)},
                )
            ]
        elif not self.scopes:
            errors["scopes"] = [
                ValidationError(_("Choose at least one scope."), code="public_api.key.no_scope")
            ]
        if errors:
            raise ValidationError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.full_clean(exclude=["organisation", "created_by", "revoked_by", "key_hash"])
        self.scopes = sorted(set(self.scopes))
        super().save(*args, **kwargs)

    @classmethod
    def issue(
        cls,
        organisation: Any,
        *,
        name: str,
        scopes: list[str],
        mode: str = KeyMode.LIVE,
        created_by: Any = None,
        expires_at: Any = None,
    ) -> tuple[ApiKey, str]:
        """Create a key; returns it with the plain key — the only time it exists in clear."""
        new = keys.generate(mode)
        key = cls(
            organisation=organisation,
            name=name.strip(),
            prefix=new.prefix,
            key_hash=new.key_hash,
            scopes=list(scopes),
            mode=mode,
            created_by=created_by,
            expires_at=expires_at,
        )
        key.save()
        return key, new.plain

    def revoke(self, by: Any = None) -> None:
        """Immediate: the next request with this key answers 401 (no positive cache)."""
        if self.revoked_at is None:
            self.revoked_at = timezone.now()
            self.revoked_by = by
            self.save(update_fields=["revoked_at", "revoked_by", "updated_at"])


class GrantKind(models.TextChoices):
    AUTHORIZATION_CODE = "authorization_code", _("Authorisation code + PKCE (acts for a person)")
    CLIENT_CREDENTIALS = "client_credentials", _("Client credentials (the organisation's server)")


class OAuthClient(AuditedModel, OrgOwnedModel):
    """An OAuth 2.0 client of one organisation (W-01-T06): the organisation's side of a
    django-oauth-toolkit ``Application`` (client id, hashed secret, redirect URIs, grant).

    ``scopes`` caps what the app may request (the consent screen and the token never carry
    more). Authorisation-code tokens act **for the person who consented** — limited by the
    token's scopes and that person's own permissions here; client-credentials tokens act for the
    organisation like an API key. Deleting the client (``disable``) deletes the application,
    which revokes every token it holds.

    No row-level security, like ``ApiKey``: token verification finds the client from the
    application before the organisation is known.
    """

    name = models.CharField(_("name"), max_length=100)
    application = models.OneToOneField(
        "oauth2_provider.Application",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="numo9_client",
        verbose_name=_("application"),
    )
    grant = models.CharField(_("grant"), max_length=24, choices=GrantKind.choices)
    scopes = ArrayField(
        models.CharField(max_length=40), verbose_name=_("scopes"), default=list, blank=True
    )
    redirect_uris = models.TextField(_("redirect URIs"), blank=True)
    disabled_at = models.DateTimeField(_("disabled"), null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "pk")
        verbose_name = _("OAuth client")
        verbose_name_plural = _("OAuth clients")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(grant__in=GrantKind.values), name="public_api_oauth_grant_valid"
            ),
        ]

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        errors: dict[str, list[Any]] = {}
        if not self.name.strip():
            errors["name"] = [ValidationError(_("Give the app a name."), code="required")]
        bad = unknown(list(self.scopes))
        if bad:
            errors["scopes"] = [
                ValidationError(
                    _("Unknown scope: %(scopes)s."),
                    code="public_api.key.unknown_scope",
                    params={"scopes": ", ".join(bad)},
                )
            ]
        elif not self.scopes:
            errors["scopes"] = [
                ValidationError(_("Choose at least one scope."), code="public_api.key.no_scope")
            ]
        if self.grant == GrantKind.AUTHORIZATION_CODE and not self.redirect_uris.split():
            errors["redirect_uris"] = [
                ValidationError(
                    _("Add at least one redirect URI."), code="public_api.oauth.no_redirect"
                )
            ]
        if errors:
            raise ValidationError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.full_clean(exclude=["organisation", "created_by", "application"])
        self.scopes = sorted(set(self.scopes))
        super().save(*args, **kwargs)

    @property
    def is_active(self) -> bool:
        return self.disabled_at is None and self.application_id is not None


class IdempotencyRecord(OrgOwnedModel):
    """One ``Idempotency-Key`` of one credential (W-01-T10): the request's fingerprint and the
    first response, replayed for 24 hours (``idempotency``). Row-level security: it holds
    response bodies."""

    credential_id = models.CharField(_("credential"), max_length=64)
    key = models.CharField(_("idempotency key"), max_length=255)
    method = models.CharField(_("method"), max_length=8)
    path = models.CharField(_("path"), max_length=500)
    request_hash = models.CharField(_("request fingerprint"), max_length=64)
    status_code = models.PositiveSmallIntegerField(_("status"), null=True, blank=True)
    response_body = models.JSONField(_("response"), null=True, blank=True)
    response_headers = models.JSONField(_("response headers"), default=dict, blank=True)
    completed_at = models.DateTimeField(_("completed"), null=True, blank=True)
    expires_at = models.DateTimeField(_("expires"))

    class Meta:
        verbose_name = _("idempotency record")
        verbose_name_plural = _("idempotency records")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["organisation", "credential_id", "key"],
                name="public_api_idempotency_once",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["organisation", "expires_at"], name="public_api_idem_expiry_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.method} {self.path} [{self.key}]"


class ExportStatus(models.TextChoices):
    QUEUED = "queued", _("Queued")
    RUNNING = "running", _("Running")
    READY = "ready", _("Ready")
    FAILED = "failed", _("Failed")
    EXPIRED = "expired", _("Expired")


class ExportFormat(models.TextChoices):
    JSONL = "jsonl", _("JSON Lines")
    CSV = "csv", _("CSV")


class LedgerExport(OrgOwnedModel):
    """A full-ledger export (W-01-T20, gap-48): every posted journal line of one book in a date
    range, written by a background job as JSON Lines or CSV, downloadable for 24 hours through a
    signed URL (``exports``). Row-level security: the file is the organisation's ledger."""

    book = models.CharField(_("book"), max_length=16)
    date_from = models.DateField(_("from"), null=True, blank=True)
    date_to = models.DateField(_("to"))
    format = models.CharField(_("format"), max_length=8, choices=ExportFormat.choices)
    status = models.CharField(
        _("status"), max_length=10, choices=ExportStatus.choices, default=ExportStatus.QUEUED
    )
    credential_id = models.CharField(_("credential"), max_length=64, blank=True)
    file_key = models.CharField(_("file"), max_length=500, blank=True)
    rows = models.PositiveIntegerField(_("rows"), default=0)
    total_debit = models.DecimalField(_("total debit"), max_digits=20, decimal_places=2, default=0)
    total_credit = models.DecimalField(
        _("total credit"), max_digits=20, decimal_places=2, default=0
    )
    sha256 = models.CharField(_("SHA-256"), max_length=64, blank=True)
    error = models.TextField(_("error"), blank=True)
    completed_at = models.DateTimeField(_("completed"), null=True, blank=True)
    expires_at = models.DateTimeField(_("expires"), null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "pk")
        verbose_name = _("ledger export")
        verbose_name_plural = _("ledger exports")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(book__in=("accounting", "tax")),
                name="public_api_export_book_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(format__in=ExportFormat.values),
                name="public_api_export_format_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"Ledger export {self.book} {self.date_from or '…'}–{self.date_to}"


# ---- Webhooks (W-01-T22) -----------------------------------------------------------------------


class EndpointStatus(models.TextChoices):
    ACTIVE = "active", _("Active")
    DISABLED = "disabled", _("Disabled")


class WebhookEndpoint(AuditedModel, OrgOwnedModel):
    """An HTTPS address of one organisation that receives signed webhook events (W-01-T22,
    ADR-0019 § Webhooks).

    - ``url`` — HTTPS only; loopback, private and link-local addresses and internal host names
      are refused (``webhooks.check_url``) unless ``NUMO9_WEBHOOKS_ALLOW_PRIVATE`` (development);
    - ``events`` — the catalogue types it subscribes to (``numo9.public_api.events``);
    - ``secret`` — the signing secret, **encrypted at rest** (S-03 ``EncryptedField``), shown in
      Settings › Developers on request; during a rotation the ``previous_secret`` keeps signing
      until ``previous_secret_expires_at`` (24 h, T25);
    - ``status`` / ``failure_count`` / ``failing_since`` / ``disabled_at`` — health: deliveries
      failing continuously for 3 days disable the endpoint (T24).
    """

    audit_masked = frozenset({"secret", "previous_secret"})
    audit_exclude = frozenset({"failure_count", "failing_since", "last_success_at"})

    url = models.URLField(_("URL"), max_length=2000)
    description = models.CharField(_("description"), max_length=200, blank=True)
    events = ArrayField(
        models.CharField(max_length=60), verbose_name=_("events"), default=list, blank=True
    )
    secret = EncryptedField(_("signing secret"), max_length=100)
    previous_secret = EncryptedField(_("previous signing secret"), max_length=100, blank=True)
    previous_secret_expires_at = models.DateTimeField(
        _("previous secret valid until"), null=True, blank=True
    )
    status = models.CharField(
        _("status"), max_length=10, choices=EndpointStatus.choices, default=EndpointStatus.ACTIVE
    )
    failure_count = models.PositiveIntegerField(_("consecutive failures"), default=0)
    failing_since = models.DateTimeField(_("failing since"), null=True, blank=True)
    last_success_at = models.DateTimeField(_("last delivered"), null=True, blank=True)
    disabled_at = models.DateTimeField(_("disabled"), null=True, blank=True)
    disabled_reason = models.CharField(_("why disabled"), max_length=200, blank=True)

    class Meta:
        ordering = ("-created_at", "pk")
        verbose_name = _("webhook endpoint")
        verbose_name_plural = _("webhook endpoints")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(status__in=EndpointStatus.values),
                name="public_api_webhook_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(url__startswith="https://"),
                name="public_api_webhook_https",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["organisation", "status"], name="public_api_webhook_org_idx"),
        ]

    def __str__(self) -> str:
        return self.url

    @property
    def is_active(self) -> bool:
        return self.status == EndpointStatus.ACTIVE and self.deleted_at is None

    def clean(self) -> None:
        from .events import unknown as unknown_events
        from .webhooks import check_url

        errors: dict[str, list[Any]] = {}
        problem = check_url(self.url)
        if problem is not None:
            errors["url"] = [problem]
        bad = unknown_events(list(self.events))
        if bad:
            errors["events"] = [
                ValidationError(
                    _("Unknown event: %(events)s."),
                    code="public_api.webhook.unknown_event",
                    params={"events": ", ".join(bad)},
                )
            ]
        elif not self.events:
            errors["events"] = [
                ValidationError(_("Choose at least one event."), code="public_api.webhook.no_event")
            ]
        if errors:
            raise ValidationError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        if kwargs.get("update_fields") is None:
            self.full_clean(exclude=["organisation", "created_by", "secret", "previous_secret"])
            self.events = sorted(set(self.events))
        super().save(*args, **kwargs)

    def signing_secrets(self, now: Any = None) -> list[str]:
        """The secrets that sign a delivery now: the current one, and the previous one while
        its 24-hour rotation window is open (T25)."""
        now = now or timezone.now()
        found = [self.secret]
        if (
            self.previous_secret
            and self.previous_secret_expires_at is not None
            and self.previous_secret_expires_at > now
        ):
            found.append(self.previous_secret)
        return found


class DeliveryStatus(models.TextChoices):
    PENDING = "pending", _("Scheduled")
    SUCCEEDED = "succeeded", _("Delivered")
    FAILED = "failed", _("Failed")  # this attempt failed; a later attempt may be scheduled
    ABANDONED = "abandoned", _("Given up")  # past the 72-hour window, or the endpoint disabled


class WebhookDelivery(OrgOwnedModel):
    """One delivery attempt of one event to one endpoint (W-01-T22): the delivery log.

    A ``pending`` row is a scheduled attempt (``scheduled_at``); the worker (T23) turns it into
    ``succeeded`` or ``failed`` with the status code, the latency and the first 2 kB of the
    response, and schedules the next attempt as a new row (``attempt`` + 1) until the event is
    72 hours old. ``event_id`` is the event's public id — the id consumers deduplicate on; a
    manual redelivery (T26) is a new row with the **same** ``event_id``.
    """

    endpoint = models.ForeignKey(
        WebhookEndpoint,
        on_delete=models.CASCADE,
        related_name="deliveries",
        verbose_name=_("endpoint"),
    )
    outbox_event = models.ForeignKey(
        "jobs.OutboxEvent",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("event"),
    )
    event_id = models.UUIDField(_("event ID"))
    event_type = models.CharField(_("event"), max_length=100)
    attempt = models.PositiveSmallIntegerField(_("attempt"), default=1)
    status = models.CharField(
        _("status"), max_length=10, choices=DeliveryStatus.choices, default=DeliveryStatus.PENDING
    )
    manual = models.BooleanField(_("sent by a person"), default=False)
    scheduled_at = models.DateTimeField(_("scheduled for"))
    attempted_at = models.DateTimeField(_("attempted"), null=True, blank=True)
    status_code = models.PositiveSmallIntegerField(_("response status"), null=True, blank=True)
    latency_ms = models.PositiveIntegerField(_("latency (ms)"), null=True, blank=True)
    response_excerpt = models.TextField(_("response (first 2 kB)"), blank=True)
    error = models.CharField(_("error"), max_length=300, blank=True)

    class Meta:
        ordering = ("-scheduled_at", "-pk")
        verbose_name = _("webhook delivery")
        verbose_name_plural = _("webhook deliveries")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(status__in=DeliveryStatus.values),
                name="public_api_delivery_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(attempt__gte=1), name="public_api_delivery_attempt_positive"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            # The worker: what is due, per endpoint, oldest first.
            models.Index(
                fields=["endpoint", "scheduled_at"],
                condition=models.Q(status="pending"),
                name="public_api_delivery_due_idx",
            ),
            models.Index(fields=["endpoint", "-scheduled_at"], name="public_api_delivery_log_idx"),
            models.Index(fields=["event_id"], name="public_api_delivery_event_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.event_type} → {self.endpoint_id} #{self.attempt}"


# ---- Request log (W-01-T27) --------------------------------------------------------------------


class ApiRequestLog(OrgOwnedModel):
    """One public API call (W-01-T27): which credential, method, path, status, latency and the
    request id — **never** a body, a query string or a header value (they can carry personal
    data). Kept 30 days (``tasks.purge``); listed in Settings › Developers › Request log."""

    credential_kind = models.CharField(_("credential type"), max_length=10)
    credential_id = models.CharField(_("credential"), max_length=64)
    credential_name = models.CharField(_("credential name"), max_length=100, blank=True)
    method = models.CharField(_("method"), max_length=8)
    path = models.CharField(_("path"), max_length=500)
    status_code = models.PositiveSmallIntegerField(_("status"))
    latency_ms = models.PositiveIntegerField(_("latency (ms)"))
    request_id = models.CharField(_("request ID"), max_length=64, blank=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        verbose_name = _("API request")
        verbose_name_plural = _("API requests")
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["organisation", "-created_at"], name="public_api_reqlog_org_idx"),
            models.Index(
                fields=["organisation", "credential_id", "-created_at"],
                name="public_api_reqlog_cred_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.method} {self.path} {self.status_code}"


# ---- Developer sandboxes (W-01-T29, [EXTRA E9]) ------------------------------------------------


class ApiSandbox(models.Model):
    """A developer's sandbox organisation (W-01-T29): a demo organisation cloned from the U-07
    seed in which **test-mode** keys work (and only there). One per developer; it follows the
    demo life cycle (idle 30 days → purged), API calls keep it alive.

    A plain table, not organisation-owned: the developer finds their sandbox from their own
    organisation's settings, and authentication checks "is this a sandbox" before any tenant
    context — it holds no business data (two ids and a date)."""

    organisation = models.OneToOneField(
        "tenancy.Organisation",
        on_delete=models.CASCADE,
        related_name="api_sandbox",
        verbose_name=_("sandbox organisation"),
    )
    developer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="api_sandboxes",
        verbose_name=_("developer"),
    )
    created_from = models.ForeignKey(
        "tenancy.Organisation",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("created from"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        verbose_name = _("API sandbox")
        verbose_name_plural = _("API sandboxes")

    def __str__(self) -> str:
        return f"sandbox {self.organisation_id} of {self.developer_id}"
