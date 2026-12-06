"""URLconf of the tax-payment provider routes alone, for a fast tenant sweep (P-06)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.taxproviders.urls"))]
