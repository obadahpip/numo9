"""URLconf of the capture routes alone, for a fast tenant sweep (E-05-T14)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.capture.urls"))]
