"""URLconf of the finance routes alone, for a fast tenant sweep (FN-01-T11)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.finance.urls"))]
