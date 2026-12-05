"""URLconf of the management KPI routes alone, for a fast tenant sweep (H-13)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.kpis.urls"))]
