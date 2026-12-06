"""URLconf of the remittance routes alone, for a fast tenant sweep (N-07-T12)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.remittances.urls"))]
