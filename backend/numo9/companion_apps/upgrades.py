"""Version upgrades of installations (W-02-T13, ADR-0022 § Versions).

When the Platform Owner approves a new version (``registry.ON_APPROVED``), every active
installation of the app on an older version is looked at:

- the new version's scopes are **within** the granted ones → upgraded at once (granted scopes =
  the new version's, the OAuth client's scopes follow — a dropped scope stops working on the next
  call);
- it **adds** scopes → ``pending_version`` = the new version ("pending consent"): the installation
  keeps running the old version with the old scopes — the added scope is unusable — until an
  Owner/Admin accepts (``accept_upgrade``, consent to exactly the new scopes) or the old version's
  retirement deadline passes: ``enforce_retirement`` (daily job) then **suspends** the
  installation with the reason; accepting later resumes it.

Every step is audited (``companion_apps.installation.upgraded`` / ``.upgrade_pending`` /
``.retirement_suspended``).
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import timezone

from numo9.audit import service as audit
from numo9.i18n.errors import api_error
from numo9.tenancy.context import org_context

from . import errors
from .models import AppInstallation, AppVersion, InstallStatus, VersionStatus
from .services import app_by_key, can_manage

RETIRED_REASON = "version_retired"


def _set_scopes(installation: AppInstallation, version: AppVersion) -> None:
    installation.app_version = version
    installation.granted_scopes = list(version.scopes)
    installation.pending_version = None
    client = installation.oauth_client
    if client is not None and client.disabled_at is None:
        client.scopes = list(version.scopes)
        client.save()


def on_version_approved(version: AppVersion) -> None:
    rows = (
        AppInstallation._base_manager.filter(app=version.app, deleted_at__isnull=True)
        .exclude(status=InstallStatus.UNINSTALLED)
        .exclude(app_version=version)
        .select_related("organisation", "app", "oauth_client")
    )
    for row in rows:
        with org_context(row.organisation):
            installation = AppInstallation.objects.select_for_update().get(pk=row.pk)
            previous = installation.app_version.version
            if set(version.scopes) <= set(installation.granted_scopes):
                _set_scopes(installation, version)
                installation.save()
                audit.record(
                    "companion_apps.installation.upgraded",
                    obj=installation,
                    meta={"from": previous, "to": version.version, "scopes": version.scopes},
                )
            else:
                installation.pending_version = version
                installation.save()
                added = sorted(set(version.scopes) - set(installation.granted_scopes))
                audit.record(
                    "companion_apps.installation.upgrade_pending",
                    obj=installation,
                    meta={"from": previous, "to": version.version, "added_scopes": added},
                )


def accept_upgrade(
    organisation: Any, key: str, *, user: Any, consent: list[str] | None
) -> AppInstallation:
    app = app_by_key(key)
    if not can_manage(user, organisation):
        raise api_error(errors.NOT_ALLOWED)
    with transaction.atomic(), org_context(organisation):
        installation: AppInstallation | None = (
            AppInstallation.objects.select_for_update(of=("self",))
            .select_related("pending_version", "app_version", "oauth_client")
            .filter(app=app, deleted_at__isnull=True)
            .exclude(status=InstallStatus.UNINSTALLED)
            .first()
        )
        if installation is None:
            raise api_error(errors.NOT_INSTALLED, app=app.display_name())
        pending = installation.pending_version
        if pending is None or pending.status != VersionStatus.APPROVED:
            raise api_error(errors.NO_PENDING_VERSION, app=app.display_name())
        if consent is None or sorted(set(consent)) != sorted(pending.scopes):
            raise api_error(errors.CONSENT_REQUIRED, app=app.display_name())
        previous = installation.app_version.version
        _set_scopes(installation, pending)
        installation.consent_by = user
        installation.consent_at = timezone.now()
        if (
            installation.status == InstallStatus.SUSPENDED
            and installation.suspended_reason == RETIRED_REASON
        ):
            installation.status = InstallStatus.INSTALLED
            installation.suspended_at = None
            installation.suspended_reason = ""
        installation.save()
        audit.record(
            "companion_apps.installation.upgraded",
            obj=installation,
            actor=user,
            meta={
                "from": previous,
                "to": pending.version,
                "scopes": pending.scopes,
                "consent": True,
            },
        )
        return installation


def enforce_retirement(now: Any = None) -> int:
    """Suspend installations still on a retired version past its deadline (forced migration)."""
    now = now or timezone.now()
    suspended = 0
    rows = AppInstallation._base_manager.filter(
        status=InstallStatus.INSTALLED,
        deleted_at__isnull=True,
        app_version__status=VersionStatus.RETIRED,
        app_version__retire_deadline__lte=now,
    ).select_related("organisation", "app_version")
    for row in rows:
        with transaction.atomic(), org_context(row.organisation):
            installation = AppInstallation.objects.select_for_update().get(pk=row.pk)
            installation.status = InstallStatus.SUSPENDED
            installation.suspended_at = now
            installation.suspended_reason = RETIRED_REASON
            installation.save()
            audit.record(
                "companion_apps.installation.retirement_suspended",
                obj=installation,
                meta={"version": installation.app_version.version},
            )
            suspended += 1
    return suspended


def install() -> None:
    from .registry import ON_APPROVED

    if on_version_approved not in ON_APPROVED:
        ON_APPROVED.append(on_version_approved)
