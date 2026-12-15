"""Kill switches (W-02-T14, ADR-0022 § Kill switches).

- **Platform, per app** — ``switch_app(app, on=False, actor, reason)``: every installation of the
  app is refused on its next call (403 ``companion_apps.suspended``) and its webhooks pause;
  ``on=True`` restores them.
- **Platform, per version** — ``switch_version(version, on=False, …)``: the same for the
  installations on that version (a bad release), and the version can't be installed.
- **Organisation, per installation** — ``suspend(organisation, key, user, reason)`` /
  ``resume(…)`` by an Owner/Admin: tokens refused, webhooks paused (kept, sent on resume).

The token guard (``enforcement.py``) and the delivery guard (``webhooks.verdict``) read these
states on every request / attempt, so a switch takes effect within one request. Every switch is
audited (platform switches in the platform log, organisation ones in the organisation's).
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import timezone

from numo9.audit import service as audit
from numo9.i18n.errors import api_error
from numo9.tenancy.context import org_context

from . import errors
from .models import AppInstallation, AppVersion, CompanionApp, InstallStatus
from .services import app_by_key, can_manage


def switch_app(app: CompanionApp, *, on: bool, actor: Any = None, reason: str = "") -> CompanionApp:
    with transaction.atomic():
        app = CompanionApp.objects.select_for_update().get(pk=app.pk)
        app.disabled_at = None if on else (app.disabled_at or timezone.now())
        app.disabled_reason = "" if on else reason.strip()[:300]
        app.disabled_by = None if on else (actor if getattr(actor, "pk", None) else None)
        app.save()
    return app


def switch_version(version: AppVersion, *, on: bool, actor: Any = None) -> AppVersion:
    with transaction.atomic():
        version = AppVersion.objects.select_for_update().get(pk=version.pk)
        version.disabled_at = None if on else (version.disabled_at or timezone.now())
        version.save()
    return version


def _active(organisation: Any, app: CompanionApp) -> AppInstallation:
    installation: AppInstallation | None = (
        AppInstallation.objects.select_for_update()
        .filter(app=app, deleted_at__isnull=True)
        .exclude(status=InstallStatus.UNINSTALLED)
        .first()
    )
    if installation is None:
        raise api_error(errors.NOT_INSTALLED, app=app.display_name())
    return installation


def suspend(organisation: Any, key: str, *, user: Any, reason: str = "") -> AppInstallation:
    app = app_by_key(key)
    if not can_manage(user, organisation):
        raise api_error(errors.NOT_ALLOWED)
    with transaction.atomic(), org_context(organisation):
        installation = _active(organisation, app)
        if installation.status != InstallStatus.SUSPENDED:
            installation.status = InstallStatus.SUSPENDED
            installation.suspended_at = timezone.now()
            installation.suspended_by = user
            installation.suspended_reason = reason.strip()[:300] or "owner"
            installation.save()
            audit.record(
                "companion_apps.installation.suspended",
                obj=installation,
                actor=user,
                meta={"app": app.key, "reason": installation.suspended_reason},
            )
        return installation


def resume(organisation: Any, key: str, *, user: Any) -> AppInstallation:
    app = app_by_key(key)
    if not can_manage(user, organisation):
        raise api_error(errors.NOT_ALLOWED)
    with transaction.atomic(), org_context(organisation):
        installation = _active(organisation, app)
        if installation.status != InstallStatus.SUSPENDED:
            raise api_error(errors.NOT_SUSPENDED, app=app.display_name())
        if installation.app_version.past_deadline():  # T13: accept the new version instead
            raise api_error(errors.UPGRADE_REQUIRED, app=app.display_name())
        installation.status = InstallStatus.INSTALLED
        installation.suspended_at = None
        installation.suspended_by = None
        installation.suspended_reason = ""
        installation.save()
        audit.record(
            "companion_apps.installation.resumed",
            obj=installation,
            actor=user,
            meta={"app": app.key},
        )
        return installation
