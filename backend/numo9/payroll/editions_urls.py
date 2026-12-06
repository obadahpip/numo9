"""CRA payroll tables routes (N-12-T13), under /api/v1/: the platform console's editions and the
organisation's tables in use. Kept apart from ``payroll/urls.py`` (pay runs, items) so the edition
endpoints stay in their own module."""

from django.urls import path

from . import editions_api as api

PLATFORM = "platform/payroll-editions"

urlpatterns = [
    path(PLATFORM, api.PlatformEditionListView.as_view(), name="platform-payroll-editions"),
    path(
        f"{PLATFORM}/template",
        api.PlatformEditionTemplateView.as_view(),
        name="platform-payroll-edition-template",
    ),
    path(
        f"{PLATFORM}/<uuid:public_id>",
        api.PlatformEditionDetailView.as_view(),
        name="platform-payroll-edition",
    ),
    path(
        f"{PLATFORM}/<uuid:public_id>/validate",
        api.PlatformEditionValidateView.as_view(),
        name="platform-payroll-edition-validate",
    ),
    path(
        f"{PLATFORM}/<uuid:public_id>/reopen",
        api.PlatformEditionReopenView.as_view(),
        name="platform-payroll-edition-reopen",
    ),
    path(
        f"{PLATFORM}/<uuid:public_id>/diff",
        api.PlatformEditionDiffView.as_view(),
        name="platform-payroll-edition-diff",
    ),
    path(
        f"{PLATFORM}/<uuid:public_id>/activate",
        api.PlatformEditionActivateView.as_view(),
        name="platform-payroll-edition-activate",
    ),
    path(
        "o/<uuid:org>/payroll/editions",
        api.OrgEditionsView.as_view(),
        name="payroll-editions",
    ),
]
