"""URLconf of the deadline calendar routes alone, for a fast tenant sweep (O-04-T16)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.deadlines.urls"))]
