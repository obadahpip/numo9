"""URLconf of the year-end routes alone, for a fast tenant sweep (N-08)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.yearend.urls"))]
