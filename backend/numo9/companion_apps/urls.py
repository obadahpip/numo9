"""Routes of the companion-app registry (W-02), mounted under ``/api/v1/``: the organisation's
Settings › Numo9 apps (T16) and Console › Companion apps (T17)."""

from django.urls import path

from . import api, console

ORG = "o/<uuid:org>/apps"
APP = f"{ORG}/<slug:key>"

PLATFORM = "platform/companion-apps"
P_APP = f"{PLATFORM}/<slug:key>"

urlpatterns = [
    # Platform console (T17): 404 for anyone without a platform role.
    path(PLATFORM, console.RegistryListView.as_view(), name="platform-companion-apps"),
    path(f"{PLATFORM}/lint", console.LintView.as_view(), name="platform-companion-apps-lint"),
    path(P_APP, console.RegistryDetailView.as_view(), name="platform-companion-app"),
    path(f"{P_APP}/kill", console.KillView.as_view(), name="platform-companion-app-kill"),
    path(
        f"{P_APP}/installations",
        console.InstallationListView.as_view(),
        name="platform-companion-app-installations",
    ),
    path(
        f"{P_APP}/versions/<str:version>/approve",
        console.ApproveVersionView.as_view(),
        name="platform-companion-app-approve",
    ),
    path(
        f"{P_APP}/versions/<str:version>/kill",
        console.VersionKillView.as_view(),
        name="platform-companion-app-version-kill",
    ),
    # Organisation (T16)
    path(ORG, api.AppCatalogueView.as_view(), name="apps"),
    path(
        f"{ORG}/installations/<uuid:public_id>/activity",
        api.InstallationActivityView.as_view(),
        name="apps-installation-activity",
    ),
    path(APP, api.AppDetailView.as_view(), name="app"),
    path(f"{APP}/install", api.AppInstallView.as_view(), name="app-install"),
    path(f"{APP}/uninstall", api.AppUninstallView.as_view(), name="app-uninstall"),
    path(f"{APP}/accept-upgrade", api.AppAcceptUpgradeView.as_view(), name="app-accept-upgrade"),
    path(f"{APP}/suspend", api.AppSuspendView.as_view(), name="app-suspend"),
    path(f"{APP}/resume", api.AppResumeView.as_view(), name="app-resume"),
]
