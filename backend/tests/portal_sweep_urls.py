"""URLconf of the client portal routes alone, for a fast tenant sweep (O-05)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.portal.urls"))]
