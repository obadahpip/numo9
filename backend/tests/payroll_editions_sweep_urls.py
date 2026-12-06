"""URLconf of the CRA payroll tables routes alone, for a fast tenant sweep (N-12-T13)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.payroll.editions_urls"))]
