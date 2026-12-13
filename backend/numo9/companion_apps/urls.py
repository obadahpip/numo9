"""Routes of the companion-app registry (W-02), mounted under ``/api/v1/``: the organisation's
Settings › Numo9 apps (T16)."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/apps"
APP = f"{ORG}/<slug:key>"

urlpatterns = [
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
