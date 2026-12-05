"""Sheets routes (L-01-T13), under /api/v1/."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/"
WORKBOOK = f"{ORG}sheets/<uuid:public_id>"
TAB = f"{ORG}sheets/<uuid:workbook_public_id>/tabs/<uuid:public_id>"

urlpatterns = [
    path(f"{ORG}sheets", api.WorkbookListView.as_view(), name="sheets"),
    path(f"{ORG}sheets/templates", api.TemplateListView.as_view(), name="sheet-templates"),
    path(f"{ORG}sheets/import", api.WorkbookImportView.as_view(), name="sheets-import"),
    path(
        f"{ORG}sheets/templates/<uuid:public_id>/instantiate",
        api.TemplateInstantiateView.as_view(),
        name="sheet-template-instantiate",
    ),
    path(WORKBOOK, api.WorkbookDetailView.as_view(), name="sheet"),
    path(f"{WORKBOOK}/tabs", api.TabListView.as_view(), name="sheet-tabs"),
    path(f"{WORKBOOK}/refresh", api.WorkbookRefreshView.as_view(), name="sheet-refresh"),
    path(f"{WORKBOOK}/export", api.WorkbookExportView.as_view(), name="sheet-export"),
    path(f"{WORKBOOK}/versions", api.VersionListView.as_view(), name="sheet-versions"),
    path(f"{WORKBOOK}/signoff", api.SignOffView.as_view(), name="sheet-signoff"),
    path(
        f"{ORG}sheets/<uuid:workbook_public_id>/versions/<uuid:public_id>/restore",
        api.VersionRestoreView.as_view(),
        name="sheet-version-restore",
    ),
    path(f"{WORKBOOK}/ledger-status", api.LedgerStatusView.as_view(), name="sheet-ledger-status"),
    path(TAB, api.TabDetailView.as_view(), name="sheet-tab"),
    path(f"{TAB}/patch", api.TabPatchView.as_view(), name="sheet-tab-patch"),
    path(f"{TAB}/changes", api.TabChangesView.as_view(), name="sheet-tab-changes"),
]
