"""URLconf of the practice-management routes alone, for a fast tenant sweep (O-02-T11)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.practice.urls"))]
