"""Models of the public API (W-01, ADR-0019).

- ``ApiKey`` (T04) — an organisation's API key: name, public prefix, keyed hash of the secret
  (the key itself is never stored), scopes, mode (live / test), who created it, when it was last
  used, when and by whom it was revoked, an optional expiry.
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
