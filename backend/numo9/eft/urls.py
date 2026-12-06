"""EFT routes, under /api/v1/ (N-06-T09): a pay run's direct-deposit file, EFT originators and
the CPA 005 decoder."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/"

urlpatterns = [
    path(
        f"{ORG}payroll/runs/<uuid:public_id>/eft-file",
        api.RunEFTFileView.as_view(),
        name="payroll-run-eft-file",
    ),
    path(
        f"{ORG}payroll/runs/<uuid:public_id>/eft-file/download",
        api.RunEFTFileDownloadView.as_view(),
        name="payroll-run-eft-file-download",
    ),
    path(f"{ORG}eft/originators", api.OriginatorListView.as_view(), name="eft-originators"),
    path(
        f"{ORG}eft/originators/<uuid:public_id>",
        api.OriginatorDetailView.as_view(),
        name="eft-originator",
    ),
    path(f"{ORG}eft/decode", api.DecodeView.as_view(), name="eft-decode"),
]
