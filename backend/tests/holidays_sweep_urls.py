"""URLconf of the statutory holiday routes alone, for a fast tenant sweep (N-13-T10)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.holidays.urls"))]
