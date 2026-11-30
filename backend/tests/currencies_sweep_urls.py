"""URLconf of the currencies routes alone, for a fast tenant sweep (R-01-T08)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.currencies.urls"))]
