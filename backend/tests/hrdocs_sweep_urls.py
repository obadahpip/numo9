"""URLconf of the HR documents routes alone, for a fast tenant sweep (M-05-T05, T10)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.hrdocs.urls"))]
