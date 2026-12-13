"""Companion-app registry models (W-02, ADR-0022).

Platform records (no organisation's data; tenancy allow-list), audited in the **platform** audit
log (``PlatformAudited``):

- ``CompanionApp`` (T03) — one Numo9-owned app: its stable ``key``, names and descriptions EN/FR,
  publisher (always ``numo9``: a database check constraint, besides the manifest schema and the
  registration service), the U-01 product it is sold as, its life-cycle ``status``, the founding
  flag and the add-on price, the platform kill switch.
- ``AppVersion`` (T03) — one version of an app's manifest: the manifest snapshot, its scopes and
  webhook events, its status (draft → approved → retired), who approved it and when, a
  retirement deadline, a per-version kill switch. An approved manifest never changes.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, ClassVar

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _

from numo9.catalogue.models import PlatformAudited

from .manifest import PUBLISHER

APP_KEY = re.compile(r"^[a-z][a-z0-9_]{1,29}$")


class AppStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    AVAILABLE = "available", _("Available")
    PLANNED = "planned", _("Planned (coming soon)")
    RETIRED = "retired", _("Retired")


class VersionStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    APPROVED = "approved", _("Approved")
    RETIRED = "retired", _("Retired")


class RegistryError(ValidationError):
    """A registry change the rules refuse (a changed key, an edited approved manifest…)."""


def _localised(texts: dict[str, str], language: str | None = None) -> str:
    language = (language or get_language() or "en").lower()
    if language.startswith("fr") and texts.get("fr"):
        return texts["fr"]
    return texts.get("en", "")


class CompanionApp(PlatformAudited, models.Model):
    """A Numo9-owned companion app of the registry (Numo9 Bank, Numo9 Receipts, Numo9 Commerce):
    what it is, its product, its status and kill switch. The publisher is always Numo9."""

    public_id = models.UUIDField(_("public ID"), default=uuid.uuid4, unique=True, editable=False)
    key = models.CharField(
        _("key"),
        max_length=30,
        unique=True,
        help_text=_("Stable identifier, e.g. 'bank'. Never changes; the product is app.<key>."),
    )
    name = models.JSONField(_("name"), default=dict, help_text=_('{"en": …, "fr": …}'))
    description = models.JSONField(
        _("description"), default=dict, help_text=_('{"en": …, "fr": …}')
    )
    publisher = models.CharField(
        _("publisher"),
        max_length=20,
        default=PUBLISHER,
        editable=False,
        help_text=_("Always numo9: only Numo9-owned apps can be registered."),
    )
    icon = models.CharField(_("icon"), max_length=40, default="app")
    status = models.CharField(
        _("status"), max_length=16, choices=AppStatus.choices, default=AppStatus.DRAFT
    )
    sort = models.PositiveIntegerField(_("sort order"), default=100)
    disabled_at = models.DateTimeField(
        _("switched off"),
        null=True,
        blank=True,
        help_text=_("Platform kill switch: every installation's calls are refused while set."),
    )
    disabled_reason = models.CharField(_("why switched off"), max_length=300, blank=True)
    disabled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("switched off by"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ("sort", "key")
        verbose_name = _("companion app")
        verbose_name_plural = _("companion apps")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(publisher=PUBLISHER), name="companion_apps_numo9_only"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=AppStatus.values),
                name="companion_apps_app_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(key__regex=APP_KEY.pattern), name="companion_apps_key_valid"
            ),
        ]

    def __str__(self) -> str:
        return self.key

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.clean()
        if not self._state.adding:
            stored = type(self)._base_manager.filter(pk=self.pk).values_list("key", flat=True)
            if stored and stored[0] != self.key:
                raise RegistryError(
                    {"key": _("An app's key never changes: its product and installations use it.")},
                    code="companion_apps.key_immutable",
                )
        super().save(*args, **kwargs)

    def audit_label(self) -> str:
        return self.display_name()

    @property
    def product_code(self) -> str:
        return f"app.{self.key}"

    def display_name(self, language: str | None = None) -> str:
        return _localised(self.name or {}, language) or self.key

    def display_description(self, language: str | None = None) -> str:
        return _localised(self.description or {}, language)

    @property
    def is_disabled(self) -> bool:
        return self.disabled_at is not None

    def clean(self) -> None:
        if self.publisher != PUBLISHER:
            raise RegistryError(
                {"publisher": _("Only Numo9-owned apps can be registered.")},
                code="companion_apps.manifest.third_party",
            )
        if not APP_KEY.match(self.key or ""):
            raise RegistryError(
                {"key": _("Use lower-case letters, digits and _ (2–30 characters).")},
                code="companion_apps.bad_key",
            )

    def latest_approved(self) -> AppVersion | None:
        found: AppVersion | None = (
            self.versions.filter(status=VersionStatus.APPROVED)
            .order_by("-approved_at", "-pk")
            .first()
        )
        return found


class AppVersion(PlatformAudited, models.Model):
    """One version of a companion app's manifest: the snapshot, its scopes and webhook events,
    status, approval and retirement deadline, and the per-version kill switch."""

    public_id = models.UUIDField(_("public ID"), default=uuid.uuid4, unique=True, editable=False)
    app = models.ForeignKey(
        CompanionApp, on_delete=models.PROTECT, related_name="versions", verbose_name=_("app")
    )
    version = models.CharField(_("version"), max_length=20, help_text=_("Semantic version."))
    manifest = models.JSONField(_("manifest"), help_text=_("The manifest as registered."))
    scopes = ArrayField(
        models.CharField(max_length=40), verbose_name=_("scopes"), default=list, blank=True
    )
    events = ArrayField(
        models.CharField(max_length=60), verbose_name=_("webhook events"), default=list, blank=True
    )
    status = models.CharField(
        _("status"), max_length=16, choices=VersionStatus.choices, default=VersionStatus.DRAFT
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("approved by"),
    )
    approved_at = models.DateTimeField(_("approved at"), null=True, blank=True)
    retired_at = models.DateTimeField(_("retired at"), null=True, blank=True)
    retire_deadline = models.DateTimeField(
        _("installations move by"),
        null=True,
        blank=True,
        help_text=_("After this moment installations still on this version are suspended."),
    )
    disabled_at = models.DateTimeField(
        _("switched off"),
        null=True,
        blank=True,
        help_text=_("Per-version kill switch: installations on it are refused while set."),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("registered by"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ("app", "-created_at", "-pk")
        verbose_name = _("app version")
        verbose_name_plural = _("app versions")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=("app", "version"), name="companion_apps_version_once"),
            models.CheckConstraint(
                condition=models.Q(status__in=VersionStatus.values),
                name="companion_apps_version_status_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(status=VersionStatus.APPROVED)
                | models.Q(approved_at__isnull=False),
                name="companion_apps_approved_has_time",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.app_id}@{self.version}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            stored = (
                type(self)
                ._base_manager.filter(pk=self.pk)
                .values_list("status", "manifest", "version")
                .first()
            )
            if (
                stored
                and stored[0] != VersionStatus.DRAFT
                and (stored[1] != self.manifest or stored[2] != self.version)
            ):
                raise RegistryError(
                    {"manifest": _("An approved manifest never changes: register a new version.")},
                    code="companion_apps.version_immutable",
                )
        self.scopes = sorted(set(self.scopes))
        self.events = sorted(set(self.events))
        super().save(*args, **kwargs)

    def audit_label(self) -> str:
        return f"{self.app.key} {self.version}"

    @property
    def is_disabled(self) -> bool:
        return self.disabled_at is not None

    def past_deadline(self, now: datetime | None = None) -> bool:
        return self.retire_deadline is not None and self.retire_deadline <= (now or timezone.now())


#: Default window between retiring a version and suspending installations still on it.
RETIREMENT_WINDOW_DAYS = 30
ZERO = Decimal("0.00")
