"""URLconf of the document routes alone, for a fast tenant sweep (X-02-T24)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.documents.urls"))]
