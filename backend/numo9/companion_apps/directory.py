"""The accountant directory's "Numo9 apps" column and filter (W-02-T24, V-01).

``installed_apps(organisation)`` — a V-01 summary provider: the keys of the apps the organisation
has installed (installed or switched off, not uninstalled), stored on its directory rows
(``OrgDirectorySummary.apps``) so practices can filter "Commerce: installed" without reading
another tenant's data. Any installation change refreshes the organisation's rows after commit.
"""

from __future__ import annotations

from typing import Any

from django.db.models.signals import post_save

from .models import AppInstallation, InstallStatus


def installed_apps(organisation: Any) -> dict[str, Any]:
    keys = (
        AppInstallation._base_manager.filter(
            organisation_id=organisation.pk, deleted_at__isnull=True
        )
        .exclude(status=InstallStatus.UNINSTALLED)
        .values_list("app__key", flat=True)
    )
    return {"apps": sorted(set(keys))}


def _changed(sender: Any, instance: AppInstallation, **kwargs: Any) -> None:
    if kwargs.get("raw"):
        return
    from numo9.workspace.summary import schedule_refresh

    schedule_refresh(instance.organisation_id)


def install() -> None:
    from numo9.workspace.summary import register_summary_provider

    register_summary_provider("companion_apps", installed_apps)
    post_save.connect(_changed, sender=AppInstallation, dispatch_uid="companion_apps_directory")
