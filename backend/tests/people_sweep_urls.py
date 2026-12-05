"""URLconf of the people (HR) routes alone, for a fast tenant sweep (M-01-T10)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.people.urls"))]
