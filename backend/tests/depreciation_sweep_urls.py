"""URLconf of the depreciation-run routes alone, for a fast tenant sweep (I-02-T11)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.assets.runs_urls"))]
