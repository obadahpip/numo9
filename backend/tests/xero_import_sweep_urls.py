"""URLconf of the Xero importer routes alone, for a fast tenant sweep (T-01)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.xero_import.urls"))]
