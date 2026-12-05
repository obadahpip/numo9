"""URLconf of the corporate tax routes alone, for a fast tenant sweep (G-08-T14)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.corptax.urls"))]
