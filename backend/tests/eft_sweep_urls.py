"""URLconf of the EFT routes alone, for a fast tenant sweep (N-06-T09)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.eft.urls"))]
