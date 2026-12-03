"""URLconf of the sheets routes alone, for a fast tenant sweep (L-01-T13)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.sheets.urls"))]
