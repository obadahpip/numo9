"""URLconf of the depreciation-template routes alone, for a fast tenant sweep (I-04-T08)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.assets.template_urls"))]
