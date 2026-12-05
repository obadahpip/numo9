"""URLconf of the management-pack routes alone, for a fast tenant sweep (K-06-T08)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.packs.urls"))]
