"""URLconf of the public website API routes alone, for a fast tenant sweep (Q-01-T06)."""

from django.urls import include, path

urlpatterns = [path("api/public/v1/", include("numo9.packages.public_urls"))]
