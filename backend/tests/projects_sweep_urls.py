"""URLconf of the projects routes alone, for a fast tenant sweep (J-01-T07)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.projects.urls"))]
