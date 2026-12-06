"""URLconf of the ROE routes alone, for a fast tenant sweep (N-09-T08)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.roe.urls"))]
