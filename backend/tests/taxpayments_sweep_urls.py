"""URLconf of the tax-payment routes alone, for a fast tenant sweep (G-09-T27)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.taxpayments.urls"))]
