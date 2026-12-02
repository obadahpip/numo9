"""CCA claim routes, under /api/v1/ (I-03-T19): ``o/<org>/tax/cca/<tax_year>`` (``cca_api``).
Included from ``numo9.urls`` beside the tax engine's routes; the tax year is a number, so these
paths never meet the tax app's."""

from django.urls import path

from . import cca_api

CCA = "o/<uuid:org>/tax/cca/<int:tax_year>"

urlpatterns = [
    path(CCA, cca_api.ScheduleView.as_view(), name="tax-cca-schedule"),
    path(f"{CCA}/post", cca_api.PostView.as_view(), name="tax-cca-post"),
    path(f"{CCA}/reopen", cca_api.ReopenView.as_view(), name="tax-cca-reopen"),
]
