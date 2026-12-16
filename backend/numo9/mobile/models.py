"""Models of the native app (Y-01).

``MobileDevice`` (Y-01-T14) — one installation of the Numo9 app that a person signed in on. It is
**not** an organisation's record (a person uses one app for all their organisations, ADR-005):
a platform model, on the tenancy allow-list, read only through ``numo9.mobile.devices`` for the
signed-in person (or by platform jobs).

- ``device_id`` is the installation's own id, made by the app (stable until it is reinstalled);
  registering again with the same id updates the row (idempotent, one row per person and id);
- ``token_family`` is the django-oauth-toolkit refresh-token family the app signed in with: it
  survives every refresh-token rotation, so revoking the device revokes exactly that sign-in's
  tokens (``RefreshToken.revoke_family``) and an access token finds its device;
- ``revoked_at`` — signed out from the app, from the device list or from the web app's session
  list (A-02-T07): the tokens are revoked and the device gets no more pushes;
- ``push_token`` — the Expo push token (Y-01-T26); ``push_token_revoked_at`` is set when Expo says
  the token is no longer valid (DeviceNotRegistered) — the device stays signed in.
"""

from __future__ import annotations

import uuid
from typing import ClassVar

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

IOS = "ios"
ANDROID = "android"
PLATFORMS: tuple[str, ...] = (IOS, ANDROID)
#: How the platform reads in a device's name ("iPhone 15 · Numo9 1.0.0" uses the model instead).
PLATFORM_NAMES: dict[str, str] = {IOS: "iOS", ANDROID: "Android"}


class MobileDevice(models.Model):
    """A phone or tablet signed in to the Numo9 app (Y-01-T14): platform, model, OS and app
    versions, Expo push token, last seen; revoked when signed out from anywhere."""

    public_id = models.UUIDField(_("public ID"), default=uuid.uuid4, unique=True, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="mobile_devices",
        verbose_name=_("person"),
    )
    device_id = models.CharField(_("installation ID"), max_length=128)
    # ios | android — a check constraint, no choices: the names read the same in both languages.
    platform = models.CharField(_("platform"), max_length=10)
    device_model = models.CharField(_("model"), max_length=100, blank=True, default="")
    os_version = models.CharField(_("system version"), max_length=32, blank=True, default="")
    app_version = models.CharField(_("app version"), max_length=32)
    push_token = models.CharField(_("push token"), max_length=255, blank=True, default="")
    push_token_revoked_at = models.DateTimeField(_("push token rejected"), null=True, blank=True)
    token_family = models.UUIDField(_("sign-in token family"), null=True, blank=True)
    last_seen_at = models.DateTimeField(_("last seen"), default=timezone.now)
    last_ip = models.GenericIPAddressField(_("last IP address"), null=True, blank=True)
    revoked_at = models.DateTimeField(_("signed out"), null=True, blank=True)
    created_at = models.DateTimeField(_("created"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated"), auto_now=True)

    class Meta:
        verbose_name = _("mobile device")
        verbose_name_plural = _("mobile devices")
        ordering = ("-last_seen_at",)
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("user", "device_id"), name="mobile_device_unique_user_device_id"
            ),
            models.CheckConstraint(
                condition=models.Q(platform__in=PLATFORMS), name="mobile_device_platform_valid"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("token_family",), name="mobile_device_token_family"),
            models.Index(fields=("push_token",), name="mobile_device_push_token"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} · {self.name}"

    @property
    def name(self) -> str:
        """As the session lists show it: "iPhone 15 · Numo9 1.0.0"."""
        model = self.device_model.strip() or PLATFORM_NAMES.get(self.platform, self.platform)
        return f"{model} · Numo9 {self.app_version}"

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None

    def audit_label(self) -> str:
        return self.name


class MobileReleasePolicy(models.Model):
    """The app versions Numo9 supports (Y-01-T15): per platform, the oldest version that may still
    be used (older ones must update before anything else) and the newest one in the stores. One
    row, edited in the platform console and read by ``GET /api/v1/mobile/config`` — a change
    takes effect on the next call, without a deploy. Empty values fall back to the settings."""

    min_version_ios = models.CharField(
        _("oldest supported iOS version"), max_length=32, blank=True, default=""
    )
    min_version_android = models.CharField(
        _("oldest supported Android version"), max_length=32, blank=True, default=""
    )
    latest_version_ios = models.CharField(
        _("latest iOS version"), max_length=32, blank=True, default=""
    )
    latest_version_android = models.CharField(
        _("latest Android version"), max_length=32, blank=True, default=""
    )
    updated_at = models.DateTimeField(_("updated"), auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("updated by"),
    )

    class Meta:
        verbose_name = _("mobile app release policy")
        verbose_name_plural = _("mobile app release policies")

    def __str__(self) -> str:
        return f"iOS ≥ {self.min_version_ios or '-'} · Android ≥ {self.min_version_android or '-'}"

    def audit_label(self) -> str:
        return "Mobile app versions"


class MobilePreferences(models.Model):
    """A person's app-wide choices (Y-01-T26): whether push notifications on the lock screen may
    show amounts — off by default (amount-free text); per-type choices are the notification
    preferences of A-07 (``NotificationPreference.push``)."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="mobile_preferences",
        verbose_name=_("person"),
    )
    show_amounts = models.BooleanField(_("show amounts in push notifications"), default=False)
    updated_at = models.DateTimeField(_("updated"), auto_now=True)

    class Meta:
        verbose_name = _("mobile app preferences")
        verbose_name_plural = _("mobile app preferences")

    def __str__(self) -> str:
        return f"{self.user_id} · amounts {'shown' if self.show_amounts else 'hidden'}"


#: ``PushMessage.status`` values (no choices: technical states, shown in no screen).
QUEUED, SENT, FAILED, DELIVERED, UNDELIVERED = (
    "queued",
    "sent",
    "failed",
    "delivered",
    "undelivered",
)
PUSH_STATUSES: tuple[str, ...] = (QUEUED, SENT, FAILED, DELIVERED, UNDELIVERED)


class PushMessage(models.Model):
    """One push notification to one device through the Expo Push API (Y-01-T26): queued, then
    sent (Expo's ticket id kept) or failed, then — by the receipts job — delivered or undelivered.
    The rendered text is kept only until it is sent; the event key stays for the record."""

    device = models.ForeignKey(
        MobileDevice,
        on_delete=models.CASCADE,
        related_name="push_messages",
        verbose_name=_("device"),
    )
    kind = models.CharField(_("event"), max_length=100)
    payload = models.JSONField(_("message"), default=dict, blank=True)
    status = models.CharField(_("status"), max_length=12, default=QUEUED)
    ticket_id = models.CharField(_("Expo ticket"), max_length=64, blank=True, default="")
    error = models.CharField(_("error"), max_length=64, blank=True, default="")
    created_at = models.DateTimeField(_("created"), auto_now_add=True)
    sent_at = models.DateTimeField(_("sent"), null=True, blank=True)
    checked_at = models.DateTimeField(_("receipt checked"), null=True, blank=True)

    class Meta:
        verbose_name = _("push message")
        verbose_name_plural = _("push messages")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(status__in=PUSH_STATUSES), name="mobile_push_status_valid"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("status", "sent_at"), name="mobile_push_status_sent"),
        ]

    def __str__(self) -> str:
        return f"{self.kind} → {self.device_id} ({self.status})"
