"""URLconf of the payroll routes alone, for a fast tenant sweep (N-02-T18)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.payroll.urls"))]
