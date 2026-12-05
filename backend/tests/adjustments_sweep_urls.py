"""URLconf of the adjusted trial balance routes alone, for a fast tenant sweep (K-10-T06)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.adjustments.urls"))]
