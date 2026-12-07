"""Xero importer routes (T-01), under /api/v1/o/<org>/imports/xero/."""

from django.urls import path

from . import api, board_api

BASE = "o/<uuid:org>/imports/xero/"
BATCH = f"{BASE}batches/<uuid:public_id>"

urlpatterns = [
    # The practice's migrations board (T-01-T52): not organisation-scoped, like every
    # /api/v1/practice/ route.
    path(
        "practice/imports/xero/board",
        board_api.MigrationsBoardView.as_view(),
        name="practice-migrations-board",
    ),
    path(f"{BATCH}/dry-run", api.BatchDryRunView.as_view(), name="xero-import-dry-run"),
    path(f"{BATCH}/import", api.BatchImportView.as_view(), name="xero-import-import"),
    path(f"{BATCH}/tieout", api.BatchTieoutView.as_view(), name="xero-import-tieout"),
    path(f"{BATCH}/exceptions", api.BatchExceptionsView.as_view(), name="xero-import-exceptions"),
    path(f"{BATCH}/undo", api.BatchUndoView.as_view(), name="xero-import-undo"),
    path(f"{BATCH}/audit", api.BatchAuditView.as_view(), name="xero-import-audit"),
    path(
        f"{BATCH}/audit/export", api.BatchAuditExportView.as_view(), name="xero-import-audit-export"
    ),
    path(f"{BATCH}/finalise", api.BatchFinaliseView.as_view(), name="xero-import-finalise"),
    path(
        f"{BATCH}/exceptions/fix",
        api.BatchExceptionFixView.as_view(),
        name="xero-import-exception-fix",
    ),
    path(
        f"{BATCH}/tieout/drill",
        api.BatchTieoutDrillView.as_view(),
        name="xero-import-tieout-drill",
    ),
    path(
        f"{BATCH}/dry-run/rows", api.BatchDryRunRowsView.as_view(), name="xero-import-dry-run-rows"
    ),
    path(
        f"{BATCH}/dry-run/export",
        api.BatchDryRunExportView.as_view(),
        name="xero-import-dry-run-export",
    ),
    path(f"{BATCH}/decisions", api.BatchDecisionsView.as_view(), name="xero-import-decisions"),
    path(
        f"{BATCH}/decisions/build",
        api.BatchDecisionsBuildView.as_view(),
        name="xero-import-decisions-build",
    ),
    path(f"{BASE}batches", api.BatchListView.as_view(), name="xero-import-batches"),
    path(BATCH, api.BatchDetailView.as_view(), name="xero-import-batch"),
    path(f"{BATCH}/files", api.BatchFilesView.as_view(), name="xero-import-files"),
    path(f"{BATCH}/files/<uuid:file_id>", api.BatchFileView.as_view(), name="xero-import-file"),
    path(
        f"{BATCH}/files/<uuid:file_id>/columns",
        api.FileColumnsView.as_view(),
        name="xero-import-columns",
    ),
    path(
        f"{BATCH}/files/<uuid:file_id>/parse",
        api.FileParseView.as_view(),
        name="xero-import-parse",
    ),
]
