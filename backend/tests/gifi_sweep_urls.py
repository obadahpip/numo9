"""URLconf of the GIFI & T2 export routes alone, for a fast tenant sweep (G-07-T08)."""

from django.urls import path

from numo9.tax import gifi_api

ORG = "api/v1/o/<uuid:org>/tax/gifi/"

urlpatterns = [
    path(f"{ORG}mappings", gifi_api.GifiMappingListView.as_view()),
    path(f"{ORG}codes", gifi_api.GifiCodeTreeView.as_view()),
    path(f"{ORG}suggest", gifi_api.GifiSuggestView.as_view()),
    path(f"{ORG}export", gifi_api.GifiExportView.as_view()),
    path(f"{ORG}export/csv", gifi_api.GifiExportCsvView.as_view()),
    path(f"{ORG}export/gfi", gifi_api.GifiExportGfiView.as_view()),
    path(f"{ORG}schedule-141", gifi_api.Schedule141View.as_view()),
]
