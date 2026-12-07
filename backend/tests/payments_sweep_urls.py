"""URLconf of the online-payments routes alone, for a fast tenant sweep (P-01-T13)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.payments.urls"))]
