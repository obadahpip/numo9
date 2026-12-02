"""Fixed-asset routes, under /api/v1/ (I-01-T14): the register (``api``), asset types and CCA
classes (``types_api``), the import (``import_api``, I-01-T20).

Every route is organisation-scoped (``o/<org>/``). The register's own routes hang off
``ASSETS`` (``o/<org>/assets``); fixed paths are listed before ``assets/<uuid>``, so a later
deliverable adds its routes by appending to ``urlpatterns`` with the same prefix — I-02's
depreciation runs: ``path(f"{ASSETS}/depreciation-runs", runs_api.….as_view(), …)`` in its own
``runs_api`` module (``depreciation-runs`` never matches the ``<uuid:public_id>`` converter).
"""

from django.urls import path

from . import api, import_api, types_api

ORG = "o/<uuid:org>/"
ASSETS = f"{ORG}assets"
ASSET = f"{ASSETS}/<uuid:public_id>"

urlpatterns = [
    path(ASSETS, api.AssetListView.as_view(), name="assets"),
    path(f"{ASSETS}/overview", api.RegisterOverviewView.as_view(), name="assets-overview"),
    path(
        f"{ASSETS}/reconciliation",
        api.ReconciliationView.as_view(),
        name="assets-reconciliation",
    ),
    path(
        f"{ASSETS}/schedule-preview",
        api.SchedulePreviewView.as_view(),
        name="assets-schedule-preview",
    ),
    path(
        f"{ASSETS}/from-bill-line",
        api.FromBillLineView.as_view(),
        name="assets-from-bill-line",
    ),
    path(
        f"{ASSETS}/from-document",
        api.FromDocumentView.as_view(),
        name="assets-from-document",
    ),
    path(f"{ASSETS}/bill-links", api.BillLinksView.as_view(), name="assets-bill-links"),
    path(f"{ASSETS}/import", import_api.AssetImportView.as_view(), name="assets-import"),
    path(ASSET, api.AssetDetailView.as_view(), name="asset"),
    path(f"{ASSET}/register", api.AssetRegisterView.as_view(), name="asset-register"),
    path(f"{ASSET}/schedule", api.AssetScheduleView.as_view(), name="asset-schedule"),
    path(f"{ORG}asset-types", types_api.AssetTypeListView.as_view(), name="asset-types"),
    path(
        f"{ORG}asset-types/<uuid:public_id>",
        types_api.AssetTypeDetailView.as_view(),
        name="asset-type",
    ),
    path(f"{ORG}cca-classes", types_api.CCAClassListView.as_view(), name="cca-classes"),
]
